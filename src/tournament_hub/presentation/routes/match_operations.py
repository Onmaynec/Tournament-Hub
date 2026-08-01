from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from redis.asyncio import Redis
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.audit import add_audit_log
from tournament_hub.application.match_operations import (
    CalendarMatch,
    build_ics_calendar,
    check_in_window,
    next_veto_step,
    normalize_map_pool,
    series_score,
    series_winner,
)
from tournament_hub.application.matches import (
    progress_completed_match,
    settle_automatic_progression,
)
from tournament_hub.application.notifications import enqueue_notification
from tournament_hub.application.rating import RatingService
from tournament_hub.domain.enums import (
    MapVetoAction,
    MatchMapStatus,
    MatchStatus,
    NotificationChannel,
    NotificationEventType,
    RescheduleStatus,
    TeamMemberRole,
)
from tournament_hub.infrastructure.config import get_settings
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.models import (
    MapPoolEntry,
    Match,
    MatchMap,
    MatchRescheduleRequest,
    MatchSubstitution,
    MatchVeto,
    RatingHistory,
    Team,
    TeamMember,
    Tournament,
)
from tournament_hub.presentation.dependencies import (
    current_claims,
    current_user_id,
    organizer_claims,
    tournament_or_404,
)
from tournament_hub.presentation.realtime import hub
from tournament_hub.presentation.schemas import (
    MapPoolEntryRead,
    MapPoolUpdate,
    MapResultCreate,
    MatchCheckInCreate,
    MatchMapRead,
    MatchRead,
    MatchScheduleUpdate,
    MatchVetoActionCreate,
    MatchVetoRead,
    RescheduleCreate,
    RescheduleRead,
    RescheduleResolve,
    SubstitutionCreate,
    SubstitutionRead,
    TechnicalResultCreate,
)

router = APIRouter(prefix="/api/v1")
settings = get_settings()
TERMINAL_STATUSES = {
    MatchStatus.COMPLETED,
    MatchStatus.TECHNICAL_WIN,
    MatchStatus.CANCELLED,
}


async def _match_or_404(session: AsyncSession, match_id: UUID) -> Match:
    match = await session.get(Match, match_id)
    if match is None:
        raise HTTPException(404, "Match not found")
    return match


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _participant_slot(match: Match, team_id: UUID) -> str:
    if match.participant_a_id == team_id:
        return "a"
    if match.participant_b_id == team_id:
        return "b"
    raise HTTPException(403, "Team is not a match participant")


async def _require_team_management(
    session: AsyncSession,
    match: Match,
    team_id: UUID,
    user_id: UUID,
    claims: dict[str, object],
) -> str:
    slot = _participant_slot(match, team_id)
    if claims.get("role") in {"owner", "organizer"}:
        return slot
    membership = await session.scalar(
        select(TeamMember.id).where(
            TeamMember.team_id == team_id,
            TeamMember.user_id == user_id,
            TeamMember.role.in_({TeamMemberRole.CAPTAIN, TeamMemberRole.DEPUTY}),
        )
    )
    if membership is None:
        raise HTTPException(403, "Captain or deputy role required")
    return slot


def _set_schedule(
    match: Match,
    scheduled_at: datetime,
    *,
    check_in_window_minutes: int,
    check_in_grace_minutes: int,
) -> None:
    scheduled = _as_utc(scheduled_at)
    match.scheduled_at = scheduled
    match.check_in_opens_at = scheduled - timedelta(minutes=check_in_window_minutes)
    match.check_in_deadline = scheduled + timedelta(minutes=check_in_grace_minutes)
    match.participant_a_checked_in = False
    match.participant_b_checked_in = False


async def _participant_user_ids(session: AsyncSession, match: Match) -> set[UUID]:
    team_ids = {
        team_id
        for team_id in (match.participant_a_id, match.participant_b_id)
        if team_id is not None
    }
    if not team_ids:
        return set()
    return set(
        await session.scalars(select(TeamMember.user_id).where(TeamMember.team_id.in_(team_ids)))
    )


async def _notify_participants(
    session: AsyncSession,
    match: Match,
    *,
    subject: str,
    message: str,
    event_type: NotificationEventType = NotificationEventType.MATCH_REMINDER,
) -> None:
    version = int(datetime.now(UTC).timestamp() * 1000)
    for user_id in await _participant_user_ids(session, match):
        await enqueue_notification(
            session,
            user_id=user_id,
            channel=NotificationChannel.DISCORD,
            event_type=event_type,
            subject=subject,
            version=version,
            payload={
                "subject": "Операции матча",
                "message": message,
                "match_id": str(match.id),
            },
        )


async def _archive_discord_room(match_id: UUID) -> None:
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        await redis.rpush(
            settings.discord_automation_queue_name,
            '{"action":"archive_room","match_id":"' + str(match_id) + '"}',
        )
    except Exception:
        pass
    finally:
        await redis.aclose()


async def _update_rating(
    session: AsyncSession,
    tournament: Tournament,
    match: Match,
) -> None:
    if match.participant_a_id is None or match.participant_b_id is None:
        return
    team_a = await session.get(Team, match.participant_a_id)
    team_b = await session.get(Team, match.participant_b_id)
    if team_a is None or team_b is None or match.winner_id is None:
        return
    score = 1.0 if match.winner_id == team_a.id else 0.0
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


async def _append_veto_action(
    session: AsyncSession,
    match: Match,
    *,
    sequence: int,
    team_id: UUID | None,
    action: MapVetoAction,
    map_name: str,
) -> MatchVeto:
    veto = MatchVeto(
        match_id=match.id,
        sequence=sequence,
        team_id=team_id,
        action=action,
        map_name=map_name,
    )
    session.add(veto)
    if action in {MapVetoAction.PICK, MapVetoAction.DECIDER}:
        map_number = (
            await session.scalar(
                select(MatchMap.map_number)
                .where(MatchMap.match_id == match.id)
                .order_by(MatchMap.map_number.desc())
                .limit(1)
            )
            or 0
        ) + 1
        session.add(
            MatchMap(
                match_id=match.id,
                map_number=map_number,
                map_name=map_name,
                picked_by_team_id=team_id if action == MapVetoAction.PICK else None,
            )
        )
    await session.flush()
    return veto


@router.put(
    "/tournaments/{tournament_id}/map-pool",
    response_model=list[MapPoolEntryRead],
)
async def replace_map_pool(
    tournament_id: UUID,
    payload: MapPoolUpdate,
    claims: dict[str, object] = Depends(organizer_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[MapPoolEntry]:
    tournament = await tournament_or_404(session, tournament_id)
    veto_exists = await session.scalar(
        select(MatchVeto.id)
        .join(Match, Match.id == MatchVeto.match_id)
        .where(Match.tournament_id == tournament_id)
        .limit(1)
    )
    if veto_exists is not None:
        raise HTTPException(409, "Map pool cannot change after a veto has started")
    try:
        map_names = normalize_map_pool(payload.maps, payload.default_series_format)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    await session.execute(delete(MapPoolEntry).where(MapPoolEntry.tournament_id == tournament_id))
    entries = [
        MapPoolEntry(
            tournament_id=tournament_id,
            map_name=map_name,
            sort_order=index,
        )
        for index, map_name in enumerate(map_names, start=1)
    ]
    session.add_all(entries)
    tournament.default_series_format = payload.default_series_format
    add_audit_log(
        session,
        action="tournament.map_pool.updated",
        actor_id=user_id,
        tournament_id=tournament_id,
        details={
            "series_format": payload.default_series_format,
            "maps": map_names,
            "role": claims.get("role"),
        },
    )
    await session.commit()
    for entry in entries:
        await session.refresh(entry)
    return entries


@router.get(
    "/tournaments/{tournament_id}/map-pool",
    response_model=list[MapPoolEntryRead],
)
async def get_map_pool(
    tournament_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> list[MapPoolEntry]:
    await tournament_or_404(session, tournament_id)
    return list(
        await session.scalars(
            select(MapPoolEntry)
            .where(MapPoolEntry.tournament_id == tournament_id, MapPoolEntry.enabled.is_(True))
            .order_by(MapPoolEntry.sort_order, MapPoolEntry.map_name)
        )
    )


@router.put("/matches/{match_id}/schedule", response_model=MatchRead)
async def schedule_match(
    match_id: UUID,
    payload: MatchScheduleUpdate,
    _: dict[str, object] = Depends(organizer_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> Match:
    match = await _match_or_404(session, match_id)
    if match.status in TERMINAL_STATUSES:
        raise HTTPException(409, "A completed match cannot be scheduled")
    if _as_utc(payload.scheduled_at) <= datetime.now(UTC):
        raise HTTPException(422, "scheduled_at must be in the future")
    match.series_format = payload.series_format
    _set_schedule(
        match,
        payload.scheduled_at,
        check_in_window_minutes=payload.check_in_window_minutes,
        check_in_grace_minutes=payload.check_in_grace_minutes,
    )
    assert match.scheduled_at is not None
    add_audit_log(
        session,
        action="match.scheduled",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={
            "match_id": match.id,
            "scheduled_at": match.scheduled_at,
            "series_format": match.series_format,
        },
    )
    await _notify_participants(
        session,
        match,
        subject=f"match-scheduled:{match.id}",
        message=(
            f"🗓️ Матч #{match.number} назначен на "
            f"{match.scheduled_at.isoformat()} ({match.series_format.value.upper()})."
        ),
    )
    await session.commit()
    await session.refresh(match)
    await hub.publish(
        match.tournament_id,
        "match.scheduled",
        {"id": str(match.id), "scheduled_at": match.scheduled_at.isoformat()},
    )
    return match


@router.post("/matches/{match_id}/check-in", response_model=MatchRead)
async def match_check_in(
    match_id: UUID,
    payload: MatchCheckInCreate,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> Match:
    match = await _match_or_404(session, match_id)
    if match.status in TERMINAL_STATUSES:
        raise HTTPException(409, "Match is already completed")
    slot = await _require_team_management(
        session,
        match,
        payload.team_id,
        user_id,
        claims,
    )
    window = check_in_window(
        datetime.now(UTC),
        match.check_in_opens_at,
        match.check_in_deadline,
    )
    if window == "unscheduled":
        raise HTTPException(409, "Match is not scheduled")
    if window == "not_open":
        raise HTTPException(409, "Match check-in is not open yet")
    if window == "closed":
        raise HTTPException(410, "Match check-in deadline has passed")

    setattr(match, f"participant_{slot}_checked_in", True)
    add_audit_log(
        session,
        action="match.checked_in",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={"match_id": match.id, "team_id": payload.team_id},
    )
    await session.commit()
    await session.refresh(match)
    await hub.publish(
        match.tournament_id,
        "match.check_in",
        {
            "id": str(match.id),
            "team_id": str(payload.team_id),
            "ready": match.participant_a_checked_in and match.participant_b_checked_in,
        },
    )
    return match


@router.post("/matches/{match_id}/veto", response_model=list[MatchVetoRead])
async def submit_veto_action(
    match_id: UUID,
    payload: MatchVetoActionCreate,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[MatchVeto]:
    match = await _match_or_404(session, match_id)
    if match.status in TERMINAL_STATUSES:
        raise HTTPException(409, "Match is already completed")
    if match.participant_a_id is None or match.participant_b_id is None:
        raise HTTPException(409, "Both match participants are required")
    if payload.team_id is None:
        raise HTTPException(422, "team_id is required for a team veto action")
    await _require_team_management(session, match, payload.team_id, user_id, claims)

    pool = list(
        await session.scalars(
            select(MapPoolEntry)
            .where(
                MapPoolEntry.tournament_id == match.tournament_id,
                MapPoolEntry.enabled.is_(True),
            )
            .order_by(MapPoolEntry.sort_order, MapPoolEntry.map_name)
        )
    )
    if not pool:
        raise HTTPException(409, "Tournament map pool is not configured")
    actions = list(
        await session.scalars(
            select(MatchVeto)
            .where(MatchVeto.match_id == match_id)
            .order_by(MatchVeto.sequence)
        )
    )
    used = {action.map_name.casefold() for action in actions}
    remaining = [entry.map_name for entry in pool if entry.map_name.casefold() not in used]
    step = next_veto_step(match.series_format, [item.action for item in actions], len(remaining))
    if step is None:
        raise HTTPException(409, "Map veto is already complete")
    if step.action == MapVetoAction.DECIDER:
        raise HTTPException(409, "The decider is selected automatically")
    expected_team_id = (
        match.participant_a_id if step.team_slot == "a" else match.participant_b_id
    )
    if payload.team_id != expected_team_id:
        raise HTTPException(409, "It is the other team's turn")
    selected_name = next(
        (name for name in remaining if name.casefold() == payload.map_name.casefold()),
        None,
    )
    if selected_name is None:
        raise HTTPException(409, "Map is not available in the remaining pool")

    await _append_veto_action(
        session,
        match,
        sequence=len(actions) + 1,
        team_id=payload.team_id,
        action=step.action,
        map_name=selected_name,
    )
    actions = list(
        await session.scalars(
            select(MatchVeto)
            .where(MatchVeto.match_id == match_id)
            .order_by(MatchVeto.sequence)
        )
    )
    used = {action.map_name.casefold() for action in actions}
    remaining = [entry.map_name for entry in pool if entry.map_name.casefold() not in used]
    next_step = next_veto_step(
        match.series_format,
        [item.action for item in actions],
        len(remaining),
    )
    if next_step is not None and next_step.action == MapVetoAction.DECIDER:
        await _append_veto_action(
            session,
            match,
            sequence=len(actions) + 1,
            team_id=None,
            action=MapVetoAction.DECIDER,
            map_name=remaining[0],
        )

    add_audit_log(
        session,
        action="match.veto.updated",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={"match_id": match.id, "map_name": selected_name, "action": step.action},
    )
    await session.commit()
    return list(
        await session.scalars(
            select(MatchVeto)
            .where(MatchVeto.match_id == match_id)
            .order_by(MatchVeto.sequence)
        )
    )


@router.get("/matches/{match_id}/veto", response_model=list[MatchVetoRead])
async def get_veto(
    match_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> list[MatchVeto]:
    await _match_or_404(session, match_id)
    return list(
        await session.scalars(
            select(MatchVeto)
            .where(MatchVeto.match_id == match_id)
            .order_by(MatchVeto.sequence)
        )
    )


@router.get("/matches/{match_id}/maps", response_model=list[MatchMapRead])
async def get_match_maps(
    match_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> list[MatchMap]:
    await _match_or_404(session, match_id)
    return list(
        await session.scalars(
            select(MatchMap)
            .where(MatchMap.match_id == match_id)
            .order_by(MatchMap.map_number)
        )
    )


@router.post("/matches/{match_id}/maps/{map_number}/result", response_model=MatchRead)
async def submit_map_result(
    match_id: UUID,
    map_number: int,
    payload: MapResultCreate,
    _: dict[str, object] = Depends(organizer_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> Match:
    match = await _match_or_404(session, match_id)
    if match.status in TERMINAL_STATUSES:
        raise HTTPException(409, "Match is already completed")
    if match.participant_a_id is None or match.participant_b_id is None:
        raise HTTPException(409, "Both match participants are required")
    match_map = await session.scalar(
        select(MatchMap).where(
            MatchMap.match_id == match_id,
            MatchMap.map_number == map_number,
        )
    )
    if match_map is None:
        raise HTTPException(404, "Match map not found")
    if match_map.status == MatchMapStatus.COMPLETED:
        raise HTTPException(409, "Map result is already recorded")

    match_map.score_a = payload.score_a
    match_map.score_b = payload.score_b
    match_map.winner_id = (
        match.participant_a_id if payload.score_a > payload.score_b else match.participant_b_id
    )
    match_map.status = MatchMapStatus.COMPLETED
    await session.flush()
    winners = [
        winner_id
        for winner_id in await session.scalars(
            select(MatchMap.winner_id).where(
                MatchMap.match_id == match_id,
                MatchMap.status == MatchMapStatus.COMPLETED,
                MatchMap.winner_id.is_not(None),
            )
        )
        if winner_id is not None
    ]
    match.score_a, match.score_b = series_score(
        match.participant_a_id,
        match.participant_b_id,
        winners,
    )
    winner_id = series_winner(
        match.participant_a_id,
        match.participant_b_id,
        winners,
        match.series_format,
    )
    if winner_id is not None:
        match.winner_id = winner_id
        match.status = MatchStatus.COMPLETED
        tournament = await session.get(Tournament, match.tournament_id)
        if tournament is None:
            raise HTTPException(404, "Tournament not found")
        await progress_completed_match(session, match)
        await settle_automatic_progression(session, match.tournament_id)
        await _update_rating(session, tournament, match)
        await _notify_participants(
            session,
            match,
            subject=f"series-completed:{match.id}",
            message=(
                f"✅ Серия матча #{match.number} завершена "
                f"со счётом {match.score_a}:{match.score_b}."
            ),
            event_type=NotificationEventType.TOURNAMENT_UPDATE,
        )
    add_audit_log(
        session,
        action="match.map_result.recorded",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={
            "match_id": match.id,
            "map_number": map_number,
            "score_a": payload.score_a,
            "score_b": payload.score_b,
        },
    )
    await session.commit()
    await session.refresh(match)
    await hub.publish(
        match.tournament_id,
        "match.map_result",
        {
            "id": str(match.id),
            "map_number": map_number,
            "score_a": match.score_a,
            "score_b": match.score_b,
            "status": match.status,
        },
    )
    if match.status == MatchStatus.COMPLETED:
        await _archive_discord_room(match.id)
    return match


@router.post(
    "/matches/{match_id}/reschedule-requests",
    response_model=RescheduleRead,
    status_code=201,
)
async def request_reschedule(
    match_id: UUID,
    payload: RescheduleCreate,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> MatchRescheduleRequest:
    match = await _match_or_404(session, match_id)
    if match.status in TERMINAL_STATUSES:
        raise HTTPException(409, "Match is already completed")
    await _require_team_management(
        session,
        match,
        payload.requested_by_team_id,
        user_id,
        claims,
    )
    if _as_utc(payload.proposed_at) <= datetime.now(UTC):
        raise HTTPException(422, "proposed_at must be in the future")
    pending = await session.scalar(
        select(MatchRescheduleRequest.id).where(
            MatchRescheduleRequest.match_id == match_id,
            MatchRescheduleRequest.status == RescheduleStatus.PENDING,
        )
    )
    if pending is not None:
        raise HTTPException(409, "A pending reschedule request already exists")
    request = MatchRescheduleRequest(
        match_id=match_id,
        requested_by_team_id=payload.requested_by_team_id,
        proposed_at=_as_utc(payload.proposed_at),
        reason=payload.reason,
    )
    session.add(request)
    add_audit_log(
        session,
        action="match.reschedule.requested",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={
            "match_id": match.id,
            "team_id": payload.requested_by_team_id,
            "proposed_at": request.proposed_at,
        },
    )
    await _notify_participants(
        session,
        match,
        subject=f"reschedule-request:{match.id}",
        message=(
            f"🔄 Для матча #{match.number} предложен перенос на "
            f"{request.proposed_at.isoformat()}."
        ),
    )
    await session.commit()
    await session.refresh(request)
    return request


@router.post(
    "/reschedule-requests/{request_id}/resolve",
    response_model=RescheduleRead,
)
async def resolve_reschedule(
    request_id: UUID,
    payload: RescheduleResolve,
    _: dict[str, object] = Depends(organizer_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> MatchRescheduleRequest:
    request = await session.get(MatchRescheduleRequest, request_id)
    if request is None:
        raise HTTPException(404, "Reschedule request not found")
    if request.status != RescheduleStatus.PENDING:
        raise HTTPException(409, "Reschedule request is already resolved")
    match = await _match_or_404(session, request.match_id)
    request.resolved_by_id = user_id
    request.resolved_at = datetime.now(UTC)
    request.resolution_note = payload.resolution_note
    if payload.approve:
        request.status = RescheduleStatus.APPROVED
        _set_schedule(
            match,
            request.proposed_at,
            check_in_window_minutes=payload.check_in_window_minutes,
            check_in_grace_minutes=payload.check_in_grace_minutes,
        )
    else:
        request.status = RescheduleStatus.REJECTED
    add_audit_log(
        session,
        action="match.reschedule.resolved",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={
            "match_id": match.id,
            "request_id": request.id,
            "status": request.status,
        },
    )
    await _notify_participants(
        session,
        match,
        subject=f"reschedule-resolved:{request.id}",
        message=(
            f"🔄 Перенос матча #{match.number}: {request.status.value}."
            + (
                f" Новое время: {match.scheduled_at.isoformat()}."
                if request.status == RescheduleStatus.APPROVED and match.scheduled_at
                else ""
            )
        ),
    )
    await session.commit()
    await session.refresh(request)
    await hub.publish(
        match.tournament_id,
        "match.rescheduled",
        {"id": str(match.id), "status": request.status},
    )
    return request


@router.post("/matches/{match_id}/technical-result", response_model=MatchRead)
async def technical_result(
    match_id: UUID,
    payload: TechnicalResultCreate,
    _: dict[str, object] = Depends(organizer_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> Match:
    match = await _match_or_404(session, match_id)
    if match.status in TERMINAL_STATUSES:
        raise HTTPException(409, "Match is already completed")
    if payload.winner_id not in {match.participant_a_id, match.participant_b_id}:
        raise HTTPException(422, "winner_id must be a match participant")
    match.winner_id = payload.winner_id
    match.score_a = payload.score_a
    match.score_b = payload.score_b
    match.technical_reason = payload.reason
    match.status = MatchStatus.TECHNICAL_WIN
    await progress_completed_match(session, match)
    await settle_automatic_progression(session, match.tournament_id)
    add_audit_log(
        session,
        action="match.technical_result",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={
            "match_id": match.id,
            "winner_id": payload.winner_id,
            "reason": payload.reason,
        },
    )
    await _notify_participants(
        session,
        match,
        subject=f"technical-result:{match.id}",
        message=f"⚠️ Матч #{match.number} завершён техническим решением: {payload.reason}",
        event_type=NotificationEventType.TOURNAMENT_UPDATE,
    )
    await session.commit()
    await session.refresh(match)
    await hub.publish(
        match.tournament_id,
        "match.technical_result",
        {"id": str(match.id), "winner_id": str(match.winner_id)},
    )
    await _archive_discord_room(match.id)
    return match


@router.post(
    "/matches/{match_id}/substitutions",
    response_model=SubstitutionRead,
    status_code=201,
)
async def create_substitution(
    match_id: UUID,
    payload: SubstitutionCreate,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> MatchSubstitution:
    match = await _match_or_404(session, match_id)
    if match.status in TERMINAL_STATUSES:
        raise HTTPException(409, "Match is already completed")
    await _require_team_management(session, match, payload.team_id, user_id, claims)
    outgoing = await session.scalar(
        select(TeamMember).where(
            TeamMember.team_id == payload.team_id,
            TeamMember.user_id == payload.outgoing_user_id,
        )
    )
    incoming = await session.scalar(
        select(TeamMember).where(
            TeamMember.team_id == payload.team_id,
            TeamMember.user_id == payload.incoming_user_id,
        )
    )
    if outgoing is None or incoming is None:
        raise HTTPException(404, "Both players must belong to the team")
    if outgoing.is_substitute:
        raise HTTPException(409, "Outgoing player is already a substitute")
    if not incoming.is_substitute:
        raise HTTPException(409, "Incoming player must be registered as a substitute")
    substitution = MatchSubstitution(
        match_id=match_id,
        team_id=payload.team_id,
        outgoing_user_id=payload.outgoing_user_id,
        incoming_user_id=payload.incoming_user_id,
        approved_by_id=user_id,
        reason=payload.reason,
    )
    session.add(substitution)
    add_audit_log(
        session,
        action="match.substitution.created",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={
            "match_id": match.id,
            "team_id": payload.team_id,
            "outgoing_user_id": payload.outgoing_user_id,
            "incoming_user_id": payload.incoming_user_id,
        },
    )
    await _notify_participants(
        session,
        match,
        subject=f"substitution:{match.id}:{payload.team_id}",
        message=f"🔁 В матче #{match.number} зарегистрирована замена состава.",
    )
    await session.commit()
    await session.refresh(substitution)
    return substitution


@router.get(
    "/matches/{match_id}/substitutions",
    response_model=list[SubstitutionRead],
)
async def get_substitutions(
    match_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> list[MatchSubstitution]:
    await _match_or_404(session, match_id)
    return list(
        await session.scalars(
            select(MatchSubstitution)
            .where(MatchSubstitution.match_id == match_id)
            .order_by(MatchSubstitution.created_at)
        )
    )


@router.get("/tournaments/{tournament_id}/calendar.ics")
async def tournament_calendar(
    tournament_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> Response:
    tournament = await tournament_or_404(session, tournament_id)
    matches = list(
        await session.scalars(
            select(Match)
            .where(
                Match.tournament_id == tournament_id,
                Match.scheduled_at.is_not(None),
            )
            .order_by(Match.scheduled_at, Match.number)
        )
    )
    team_ids = {
        team_id
        for match in matches
        for team_id in (match.participant_a_id, match.participant_b_id)
        if team_id is not None
    }
    names = {
        team.id: team.name
        for team in await session.scalars(select(Team).where(Team.id.in_(team_ids)))
    }
    public_url = f"{settings.public_base_url.rstrip('/')}/tournaments/{tournament.slug}"
    calendar = build_ics_calendar(
        tournament.name,
        [
            CalendarMatch(
                match_id=match.id,
                number=match.number,
                scheduled_at=match.scheduled_at,
                series_format=match.series_format,
                participant_a=(
                    names.get(match.participant_a_id, "TBD")
                    if match.participant_a_id is not None
                    else "TBD"
                ),
                participant_b=(
                    names.get(match.participant_b_id, "TBD")
                    if match.participant_b_id is not None
                    else "TBD"
                ),
                public_url=public_url,
            )
            for match in matches
            if match.scheduled_at is not None
        ],
    )
    filename = f"{tournament.slug}-matches.ics"
    return Response(
        content=calendar,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
