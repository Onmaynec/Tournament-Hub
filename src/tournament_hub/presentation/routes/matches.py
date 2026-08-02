from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.matches import (
    progress_completed_match,
    settle_automatic_progression,
)
from tournament_hub.application.notifications import enqueue_notification
from tournament_hub.application.rating import RatingService
from tournament_hub.domain.enums import (
    MatchStatus,
    NotificationChannel,
    NotificationEventType,
    SeriesFormat,
    TournamentFormat,
)
from tournament_hub.infrastructure.config import get_settings
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.models import (
    Dispute,
    Match,
    MatchResultSubmission,
    RatingHistory,
    Team,
    TeamMember,
    Tournament,
)
from tournament_hub.presentation.dependencies import current_claims
from tournament_hub.presentation.realtime import hub
from tournament_hub.presentation.schemas import DisputeCreate, MatchRead, ResultCreate

router = APIRouter(prefix="/api/v1")
settings = get_settings()


@router.post("/matches/{match_id}/results", response_model=MatchRead)
async def submit_result(
    match_id: UUID,
    payload: ResultCreate,
    session: AsyncSession = Depends(get_session),
    _: dict[str, object] = Depends(current_claims),
) -> Match:
    match = await session.get(Match, match_id)
    if match is None:
        raise HTTPException(404, "Match not found")
    if payload.submitted_by_team_id not in {match.participant_a_id, match.participant_b_id}:
        raise HTTPException(403, "Not a match participant")
    if match.status in {
        MatchStatus.COMPLETED,
        MatchStatus.TECHNICAL_WIN,
        MatchStatus.CANCELLED,
    }:
        raise HTTPException(409, "Match is already completed")
    if match.series_format != SeriesFormat.BO1:
        raise HTTPException(409, "BO3 and BO5 results must be submitted map by map")
    if await session.scalar(
        select(MatchResultSubmission.id).where(
            MatchResultSubmission.match_id == match_id,
            MatchResultSubmission.submitted_by_team_id == payload.submitted_by_team_id,
        )
    ):
        raise HTTPException(409, "Result has already been submitted by this team")

    session.add(MatchResultSubmission(match_id=match_id, **payload.model_dump()))
    await session.flush()
    submissions = list(
        await session.scalars(
            select(MatchResultSubmission)
            .where(MatchResultSubmission.match_id == match_id)
            .order_by(MatchResultSubmission.created_at)
        )
    )
    match.status = MatchStatus.RESULT_SUBMITTED
    if len(submissions) == 2:
        first, second = submissions
        if (first.score_a, first.score_b) != (second.score_a, second.score_b):
            match.status = MatchStatus.DISPUTED
        else:
            tournament = await session.get(Tournament, match.tournament_id)
            if tournament is None:
                raise HTTPException(404, "Tournament not found")
            is_draw = first.score_a == first.score_b
            if is_draw and tournament.format != TournamentFormat.ROUND_ROBIN:
                raise HTTPException(422, "Draw is allowed only for Round Robin")

            match.score_a, match.score_b = first.score_a, first.score_b
            match.winner_id = None
            if not is_draw:
                match.winner_id = (
                    match.participant_a_id
                    if first.score_a > first.score_b
                    else match.participant_b_id
                )
            match.status = MatchStatus.COMPLETED
            await progress_completed_match(session, match)
            await settle_automatic_progression(session, match.tournament_id)
            await _update_rating(session, tournament, match, is_draw=is_draw)
            participant_ids = {
                item
                for item in (match.participant_a_id, match.participant_b_id)
                if item is not None
            }
            recipients = set(
                await session.scalars(
                    select(TeamMember.user_id).where(TeamMember.team_id.in_(participant_ids))
                )
            )
            for recipient_id in recipients:
                await enqueue_notification(
                    session,
                    user_id=recipient_id,
                    channel=NotificationChannel.DISCORD,
                    event_type=NotificationEventType.TOURNAMENT_UPDATE,
                    subject=f"match-result:{match.id}",
                    payload={
                        "subject": "Результат матча подтверждён",
                        "message": (
                            f"✅ Матч #{match.number} завершён со счётом "
                            f"{match.score_a}:{match.score_b}."
                        ),
                        "match_id": str(match.id),
                    },
                )

    await session.commit()
    await session.refresh(match)
    await hub.publish(
        match.tournament_id,
        "match.updated",
        {"id": str(match.id), "status": match.status},
    )
    if match.status in {MatchStatus.COMPLETED, MatchStatus.TECHNICAL_WIN}:
        redis = Redis.from_url(settings.redis_url, decode_responses=True)
        try:
            await redis.rpush(
                settings.discord_automation_queue_name,
                '{"action":"archive_room","match_id":"' + str(match.id) + '"}',
            )
        except Exception:
            pass
        finally:
            await redis.aclose()
    return match


async def _update_rating(
    session: AsyncSession,
    tournament: Tournament,
    match: Match,
    *,
    is_draw: bool,
) -> None:
    if match.participant_a_id is None or match.participant_b_id is None:
        return
    team_a = await session.get(Team, match.participant_a_id)
    team_b = await session.get(Team, match.participant_b_id)
    if team_a is None or team_b is None:
        return
    score = 0.5 if is_draw else (1.0 if match.winner_id == team_a.id else 0.0)
    change = RatingService().calculate(team_a.rating, team_b.rating, score)
    team_a.rating, team_b.rating = change.new_a, change.new_b
    session.add_all(
        [
            RatingHistory(
                team_id=team_a.id,
                opponent_id=team_b.id,
                tournament_id=tournament.id,
                match_id=match.id,
                season_id=tournament.season_id,
                old_rating=change.old_a,
                new_rating=change.new_a,
                delta=change.new_a - change.old_a,
            ),
            RatingHistory(
                team_id=team_b.id,
                opponent_id=team_a.id,
                tournament_id=tournament.id,
                match_id=match.id,
                season_id=tournament.season_id,
                old_rating=change.old_b,
                new_rating=change.new_b,
                delta=change.new_b - change.old_b,
            ),
        ]
    )


@router.post("/matches/{match_id}/disputes", status_code=201)
async def open_dispute(
    match_id: UUID,
    payload: DisputeCreate,
    session: AsyncSession = Depends(get_session),
    _: dict[str, object] = Depends(current_claims),
) -> dict[str, str]:
    match = await session.get(Match, match_id)
    if match is None:
        raise HTTPException(404, "Match not found")
    if await session.scalar(select(Dispute).where(Dispute.match_id == match_id)):
        raise HTTPException(409, "Dispute already exists")
    dispute = Dispute(match_id=match_id, **payload.model_dump())
    session.add(dispute)
    match.status = MatchStatus.DISPUTED
    participant_ids = {
        item for item in (match.participant_a_id, match.participant_b_id) if item is not None
    }
    recipients = set(
        await session.scalars(
            select(TeamMember.user_id).where(TeamMember.team_id.in_(participant_ids))
        )
    )
    for recipient_id in recipients:
        await enqueue_notification(
            session,
            user_id=recipient_id,
            channel=NotificationChannel.DISCORD,
            event_type=NotificationEventType.DISPUTE_UPDATE,
            subject=f"dispute:{match.id}",
            payload={
                "subject": "Открыт спор по матчу",
                "message": f"⚖️ По матчу #{match.number} открыт спор: {payload.reason}.",
                "match_id": str(match.id),
            },
        )
    await session.commit()
    await hub.publish(match.tournament_id, "dispute.opened", {"id": str(dispute.id)})
    return {"id": str(dispute.id), "status": dispute.status}


@router.get("/leaderboard")
async def leaderboard(session: AsyncSession = Depends(get_session)) -> list[dict[str, object]]:
    teams = await session.scalars(select(Team).order_by(Team.rating.desc()).limit(100))
    return [
        {"position": index, "id": str(team.id), "name": team.name, "rating": team.rating}
        for index, team in enumerate(teams, start=1)
    ]
