from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.rating import RatingService
from tournament_hub.domain.enums import MatchStatus
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.models import Dispute, Match, MatchResultSubmission, Team
from tournament_hub.presentation.dependencies import current_claims
from tournament_hub.presentation.realtime import hub
from tournament_hub.presentation.schemas import DisputeCreate, MatchRead, ResultCreate

router = APIRouter(prefix="/api/v1")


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
    if match.status in {MatchStatus.COMPLETED, MatchStatus.TECHNICAL_WIN}:
        raise HTTPException(409, "Match is already completed")
    session.add(MatchResultSubmission(match_id=match_id, **payload.model_dump()))
    await session.flush()
    submissions = list(
        await session.scalars(
            select(MatchResultSubmission).where(MatchResultSubmission.match_id == match_id)
        )
    )
    match.status = MatchStatus.RESULT_SUBMITTED
    if len(submissions) == 2:
        first, second = submissions
        if (first.score_a, first.score_b) != (second.score_a, second.score_b):
            match.status = MatchStatus.DISPUTED
        elif first.score_a == first.score_b:
            raise HTTPException(422, "Draw is not allowed")
        else:
            match.score_a, match.score_b = first.score_a, first.score_b
            match.winner_id = (
                match.participant_a_id if first.score_a > first.score_b else match.participant_b_id
            )
            match.status = MatchStatus.COMPLETED
            if match.next_match_number and match.winner_id:
                target = await session.scalar(
                    select(Match).where(
                        Match.tournament_id == match.tournament_id,
                        Match.number == match.next_match_number,
                    )
                )
                if target is not None:
                    setattr(target, f"participant_{match.next_slot}_id", match.winner_id)
                    if target.participant_a_id and target.participant_b_id:
                        target.status = MatchStatus.READY
            team_a = await session.get(Team, match.participant_a_id)
            team_b = await session.get(Team, match.participant_b_id)
            if team_a and team_b:
                score = 1.0 if match.winner_id == team_a.id else 0.0
                change = RatingService().calculate(team_a.rating, team_b.rating, score)
                team_a.rating, team_b.rating = change.new_a, change.new_b
    await session.commit()
    await session.refresh(match)
    await hub.publish(match.tournament_id, "match.updated", {"id": str(match.id)})
    return match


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
    await session.commit()
    return {"id": str(dispute.id), "status": dispute.status}


@router.get("/leaderboard")
async def leaderboard(session: AsyncSession = Depends(get_session)) -> list[dict[str, object]]:
    teams = await session.scalars(select(Team).order_by(Team.rating.desc()).limit(100))
    return [{"id": str(team.id), "name": team.name, "rating": team.rating} for team in teams]
