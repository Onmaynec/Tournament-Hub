from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.audit import add_audit_log
from tournament_hub.application.live_matches import (
    LiveClock,
    active_duration_seconds,
    as_utc,
    summarize_live_sessions,
    transition_live_clock,
)
from tournament_hub.domain.enums import (
    BroadcastStatus,
    MatchStatus,
    MatchTimelineEventType,
    UserRole,
)
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.live_models import (
    MatchBroadcast,
    MatchLiveSession,
    MatchRefereeAssignment,
    MatchTimelineEvent,
)
from tournament_hub.infrastructure.models import (
    Match,
    MatchMap,
    MatchRescheduleRequest,
    MatchVeto,
    Team,
    Tournament,
    User,
)
from tournament_hub.presentation.dependencies import (
    current_claims,
    current_user_id,
    organizer_claims,
    tournament_or_404,
)
from tournament_hub.presentation.live_schemas import (
    BroadcastRead,
    BroadcastUpsert,
    LiveActionCreate,
    LiveMatchConsoleRead,
    LiveSessionRead,
    PublicMatchCenterRead,
    PublicTimelineEventRead,
    RefereeAssignmentRead,
    RefereeAssignmentUpsert,
    TimelineEventCreate,
    TimelineEventRead,
    TournamentLiveAnalyticsRead,
)
from tournament_hub.presentation.realtime import hub
from tournament_hub.presentation.schemas import (
    MatchMapRead,
    MatchRead,
    MatchVetoRead,
    TournamentRead,
)

router = APIRouter(prefix="/api/v1")
CONTROL_EVENT_TYPES = {
    MatchTimelineEventType.START,
    MatchTimelineEventType.PAUSE,
    MatchTimelineEventType.RESUME,
    MatchTimelineEventType.END,
}
INCIDENT_EVENT_TYPES = {
    MatchTimelineEventType.WARNING,
    MatchTimelineEventType.PENALTY,
    MatchTimelineEventType.TECHNICAL_ISSUE,
}


async def _match_or_404(session: AsyncSession, match_id: UUID) -> Match:
    match = await session.get(Match, match_id)
    if match is None:
        raise HTTPException(404, "Match not found")
    return match


async def _assignment(
    session: AsyncSession,
    match_id: UUID,
) -> MatchRefereeAssignment | None:
    return await session.scalar(
        select(MatchRefereeAssignment).where(MatchRefereeAssignment.match_id == match_id)
    )


async def _require_match_official(
    session: AsyncSession,
    match_id: UUID,
    user_id: UUID,
    claims: dict[str, object],
) -> None:
    if claims.get("role") in {"owner", "organizer"}:
        return
    if claims.get("role") != "judge":
        raise HTTPException(403, "Referee or organizer role required")
    assignment = await _assignment(session, match_id)
    if assignment is None or assignment.referee_id != user_id:
        raise HTTPException(403, "The referee is not assigned to this match")


async def _next_sequence(session: AsyncSession, match_id: UUID) -> int:
    current = await session.scalar(
        select(func.max(MatchTimelineEvent.sequence)).where(
            MatchTimelineEvent.match_id == match_id
        )
    )
    return int(current or 0) + 1


async def _append_timeline(
    session: AsyncSession,
    *,
    match_id: UUID,
    event_type: MatchTimelineEventType,
    created_by_id: UUID | None,
    note: str = "",
    event_data: dict[str, object] | None = None,
) -> MatchTimelineEvent:
    event = MatchTimelineEvent(
        match_id=match_id,
        sequence=await _next_sequence(session, match_id),
        event_type=event_type,
        created_by_id=created_by_id,
        note=note,
        event_data=event_data or {},
    )
    session.add(event)
    await session.flush()
    return event


def _clock_from_session(live: MatchLiveSession | None) -> LiveClock:
    if live is None:
        return LiveClock()
    return LiveClock(
        state=live.state,
        started_at=live.started_at,
        paused_at=live.paused_at,
        ended_at=live.ended_at,
        total_pause_seconds=live.total_pause_seconds,
    )


def _session_read(match_id: UUID, live: MatchLiveSession | None) -> LiveSessionRead:
    clock = _clock_from_session(live)
    return LiveSessionRead(
        id=live.id if live is not None else None,
        match_id=match_id,
        state=clock.state,
        started_at=clock.started_at,
        paused_at=clock.paused_at,
        ended_at=clock.ended_at,
        total_pause_seconds=clock.total_pause_seconds,
        active_duration_seconds=active_duration_seconds(clock),
        updated_by_id=live.updated_by_id if live is not None else None,
    )


async def _assignment_read(
    session: AsyncSession,
    assignment: MatchRefereeAssignment | None,
) -> RefereeAssignmentRead | None:
    if assignment is None:
        return None
    referee = await session.get(User, assignment.referee_id)
    return RefereeAssignmentRead(
        id=assignment.id,
        match_id=assignment.match_id,
        referee_id=assignment.referee_id,
        referee_name=referee.display_name if referee is not None else "Unknown referee",
        assigned_by_id=assignment.assigned_by_id,
        notes=assignment.notes,
    )


async def _match_context(
    session: AsyncSession,
    match: Match,
) -> tuple[Tournament, Team | None, Team | None]:
    tournament = await session.get(Tournament, match.tournament_id)
    if tournament is None:
        raise HTTPException(404, "Tournament not found")
    team_a = await session.get(Team, match.participant_a_id) if match.participant_a_id else None
    team_b = await session.get(Team, match.participant_b_id) if match.participant_b_id else None
    return tournament, team_a, team_b


async def _live_payload(
    session: AsyncSession,
    match: Match,
) -> LiveMatchConsoleRead:
    tournament, team_a, team_b = await _match_context(session, match)
    assignment = await _assignment(session, match.id)
    live = await session.scalar(
        select(MatchLiveSession).where(MatchLiveSession.match_id == match.id)
    )
    broadcast = await session.scalar(
        select(MatchBroadcast).where(MatchBroadcast.match_id == match.id)
    )
    maps = list(
        await session.scalars(
            select(MatchMap)
            .where(MatchMap.match_id == match.id)
            .order_by(MatchMap.map_number)
        )
    )
    veto = list(
        await session.scalars(
            select(MatchVeto)
            .where(MatchVeto.match_id == match.id)
            .order_by(MatchVeto.sequence)
        )
    )
    timeline = list(
        await session.scalars(
            select(MatchTimelineEvent)
            .where(MatchTimelineEvent.match_id == match.id)
            .order_by(MatchTimelineEvent.sequence)
        )
    )
    return LiveMatchConsoleRead(
        tournament=TournamentRead.model_validate(tournament),
        match=MatchRead.model_validate(match),
        participant_a_name=team_a.name if team_a else None,
        participant_a_tag=team_a.tag if team_a else None,
        participant_b_name=team_b.name if team_b else None,
        participant_b_tag=team_b.tag if team_b else None,
        referee=await _assignment_read(session, assignment),
        session=_session_read(match.id, live),
        broadcast=BroadcastRead.model_validate(broadcast) if broadcast else None,
        maps=[MatchMapRead.model_validate(item) for item in maps],
        veto=[MatchVetoRead.model_validate(item) for item in veto],
        timeline=[TimelineEventRead.model_validate(item) for item in timeline],
    )


@router.get("/matches/{match_id}/live-console", response_model=LiveMatchConsoleRead)
async def live_match_console(
    match_id: UUID,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> LiveMatchConsoleRead:
    match = await _match_or_404(session, match_id)
    await _require_match_official(session, match_id, user_id, claims)
    return await _live_payload(session, match)


@router.put("/matches/{match_id}/referee", response_model=RefereeAssignmentRead)
async def assign_referee(
    match_id: UUID,
    payload: RefereeAssignmentUpsert,
    _: dict[str, object] = Depends(organizer_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> RefereeAssignmentRead:
    match = await _match_or_404(session, match_id)
    referee = await session.get(User, payload.referee_id)
    if referee is None:
        raise HTTPException(404, "Referee user not found")
    if referee.role not in {UserRole.JUDGE, UserRole.ORGANIZER, UserRole.OWNER}:
        raise HTTPException(422, "Assigned user must have judge or organizer role")
    assignment = await _assignment(session, match_id)
    if assignment is None:
        assignment = MatchRefereeAssignment(
            match_id=match_id,
            referee_id=payload.referee_id,
            assigned_by_id=user_id,
            notes=payload.notes,
        )
        session.add(assignment)
    else:
        assignment.referee_id = payload.referee_id
        assignment.assigned_by_id = user_id
        assignment.notes = payload.notes
    add_audit_log(
        session,
        action="match.referee.assigned",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={"match_id": match.id, "referee_id": payload.referee_id},
    )
    await session.commit()
    await session.refresh(assignment)
    result = await _assignment_read(session, assignment)
    assert result is not None
    await hub.publish(
        match.tournament_id,
        "match.referee.assigned",
        {"id": str(match.id), "referee_id": str(payload.referee_id)},
    )
    return result


@router.put("/matches/{match_id}/broadcast", response_model=BroadcastRead)
async def upsert_broadcast(
    match_id: UUID,
    payload: BroadcastUpsert,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> MatchBroadcast:
    match = await _match_or_404(session, match_id)
    await _require_match_official(session, match_id, user_id, claims)
    broadcast = await session.scalar(
        select(MatchBroadcast).where(MatchBroadcast.match_id == match_id)
    )
    if broadcast is None:
        broadcast = MatchBroadcast(match_id=match_id, stream_url=payload.stream_url)
        session.add(broadcast)
    broadcast.platform = payload.platform
    broadcast.stream_url = payload.stream_url
    broadcast.title = payload.title
    broadcast.language = payload.language.lower()
    broadcast.caster_names = payload.caster_names
    broadcast.status = payload.status
    broadcast.is_featured = payload.is_featured
    if payload.status == BroadcastStatus.LIVE and broadcast.started_at is None:
        broadcast.started_at = datetime.now(UTC)
    if payload.status == BroadcastStatus.ENDED and broadcast.ended_at is None:
        broadcast.ended_at = datetime.now(UTC)
    await _append_timeline(
        session,
        match_id=match_id,
        event_type=MatchTimelineEventType.BROADCAST,
        created_by_id=user_id,
        note=f"Broadcast status: {payload.status.value}",
        event_data={"platform": payload.platform.value, "featured": payload.is_featured},
    )
    add_audit_log(
        session,
        action="match.broadcast.updated",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={
            "match_id": match.id,
            "platform": payload.platform,
            "status": payload.status,
            "featured": payload.is_featured,
        },
    )
    await session.commit()
    await session.refresh(broadcast)
    await hub.publish(
        match.tournament_id,
        "match.broadcast.updated",
        {"id": str(match.id), "status": broadcast.status, "url": broadcast.stream_url},
    )
    return broadcast


@router.post("/matches/{match_id}/live/{action}", response_model=LiveMatchConsoleRead)
async def control_live_match(
    match_id: UUID,
    action: str,
    payload: LiveActionCreate,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> LiveMatchConsoleRead:
    match = await _match_or_404(session, match_id)
    await _require_match_official(session, match_id, user_id, claims)
    if match.status in {MatchStatus.COMPLETED, MatchStatus.TECHNICAL_WIN, MatchStatus.CANCELLED}:
        raise HTTPException(409, "A terminal match cannot be controlled live")
    if match.participant_a_id is None or match.participant_b_id is None:
        raise HTTPException(409, "Both participants are required")

    live = await session.scalar(
        select(MatchLiveSession).where(MatchLiveSession.match_id == match_id)
    )
    if live is None:
        live = MatchLiveSession(match_id=match_id, updated_by_id=user_id)
        session.add(live)
        await session.flush()
    try:
        next_clock = transition_live_clock(_clock_from_session(live), action, datetime.now(UTC))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc

    live.state = next_clock.state
    live.started_at = next_clock.started_at
    live.paused_at = next_clock.paused_at
    live.ended_at = next_clock.ended_at
    live.total_pause_seconds = next_clock.total_pause_seconds
    live.updated_by_id = user_id

    event_type = MatchTimelineEventType(action)
    default_notes = {
        "start": "Match started",
        "pause": "Match paused",
        "resume": "Match resumed",
        "end": "Live session ended",
    }
    await _append_timeline(
        session,
        match_id=match_id,
        event_type=event_type,
        created_by_id=user_id,
        note=payload.note or default_notes[action],
    )
    broadcast = await session.scalar(
        select(MatchBroadcast).where(MatchBroadcast.match_id == match_id)
    )
    if broadcast is not None and action == "start":
        broadcast.status = BroadcastStatus.LIVE
        broadcast.started_at = broadcast.started_at or datetime.now(UTC)
    if broadcast is not None and action == "end":
        broadcast.status = BroadcastStatus.ENDED
        broadcast.ended_at = datetime.now(UTC)

    add_audit_log(
        session,
        action=f"match.live.{action}",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={"match_id": match.id, "state": next_clock.state},
    )
    await session.commit()
    await hub.publish(
        match.tournament_id,
        f"match.live.{action}",
        {"id": str(match.id), "state": next_clock.state},
    )
    return await _live_payload(session, match)


@router.post("/matches/{match_id}/timeline", response_model=TimelineEventRead, status_code=201)
async def add_timeline_event(
    match_id: UUID,
    payload: TimelineEventCreate,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> MatchTimelineEvent:
    match = await _match_or_404(session, match_id)
    await _require_match_official(session, match_id, user_id, claims)
    if payload.event_type in CONTROL_EVENT_TYPES:
        raise HTTPException(422, "Use the live control endpoint for lifecycle events")
    event = await _append_timeline(
        session,
        match_id=match_id,
        event_type=payload.event_type,
        created_by_id=user_id,
        note=payload.note,
        event_data=payload.event_data,
    )
    add_audit_log(
        session,
        action="match.timeline.event",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={"match_id": match.id, "event_type": payload.event_type},
    )
    await session.commit()
    await session.refresh(event)
    await hub.publish(
        match.tournament_id,
        "match.timeline.event",
        {"id": str(match.id), "event_type": event.event_type, "sequence": event.sequence},
    )
    return event


@router.get("/public/matches/{match_id}", response_model=PublicMatchCenterRead)
async def public_match_center(
    match_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> PublicMatchCenterRead:
    match = await _match_or_404(session, match_id)
    payload = await _live_payload(session, match)
    return PublicMatchCenterRead(
        tournament=payload.tournament,
        match=payload.match,
        participant_a_name=payload.participant_a_name,
        participant_a_tag=payload.participant_a_tag,
        participant_b_name=payload.participant_b_name,
        participant_b_tag=payload.participant_b_tag,
        referee_name=payload.referee.referee_name if payload.referee else None,
        session=payload.session,
        broadcast=payload.broadcast,
        maps=payload.maps,
        veto=payload.veto,
        timeline=[
            PublicTimelineEventRead(
                sequence=event.sequence,
                event_type=event.event_type,
                note=event.note,
                occurred_at=event.occurred_at,
            )
            for event in payload.timeline
        ],
    )


@router.get(
    "/tournaments/{tournament_id}/live-analytics",
    response_model=TournamentLiveAnalyticsRead,
)
async def tournament_live_analytics(
    tournament_id: UUID,
    _: dict[str, object] = Depends(organizer_claims),
    session: AsyncSession = Depends(get_session),
) -> TournamentLiveAnalyticsRead:
    await tournament_or_404(session, tournament_id)
    matches = list(
        await session.scalars(select(Match).where(Match.tournament_id == tournament_id))
    )
    match_ids = [match.id for match in matches]
    live_sessions = (
        list(
            await session.scalars(
                select(MatchLiveSession).where(MatchLiveSession.match_id.in_(match_ids))
            )
        )
        if match_ids
        else []
    )
    clocks = [_clock_from_session(item) for item in live_sessions]
    summary = summarize_live_sessions(clocks)
    reschedule_requests = (
        int(
            await session.scalar(
                select(func.count(MatchRescheduleRequest.id)).where(
                    MatchRescheduleRequest.match_id.in_(match_ids)
                )
            )
            or 0
        )
        if match_ids
        else 0
    )
    incident_count = (
        int(
            await session.scalar(
                select(func.count(MatchTimelineEvent.id)).where(
                    MatchTimelineEvent.match_id.in_(match_ids),
                    MatchTimelineEvent.event_type.in_(INCIDENT_EVENT_TYPES),
                )
            )
            or 0
        )
        if match_ids
        else 0
    )
    featured_broadcasts = (
        int(
            await session.scalar(
                select(func.count(MatchBroadcast.id)).where(
                    MatchBroadcast.match_id.in_(match_ids),
                    MatchBroadcast.is_featured.is_(True),
                )
            )
            or 0
        )
        if match_ids
        else 0
    )
    now = datetime.now(UTC)
    no_show_matches = sum(
        match.check_in_deadline is not None
        and as_utc(match.check_in_deadline) < now
        and not (match.participant_a_checked_in and match.participant_b_checked_in)
        for match in matches
    )
    return TournamentLiveAnalyticsRead(
        sessions=summary.sessions,
        live_matches=summary.live_matches,
        paused_matches=summary.paused_matches,
        ended_matches=summary.ended_matches,
        average_active_seconds=summary.average_active_seconds,
        total_pause_seconds=summary.total_pause_seconds,
        no_show_matches=no_show_matches,
        reschedule_requests=reschedule_requests,
        technical_results=sum(match.status == MatchStatus.TECHNICAL_WIN for match in matches),
        timeline_incidents=incident_count,
        featured_broadcasts=featured_broadcasts,
    )
