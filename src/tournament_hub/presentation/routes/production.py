from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.audit import add_audit_log
from tournament_hub.application.production import (
    SlaPolicy,
    SlaSnapshot,
    current_marker_offset,
    evaluate_sla,
    validate_marker_offset,
)
from tournament_hub.domain.enums import (
    CrewMemberStatus,
    MatchCrewRole,
    MatchTimelineEventType,
    SlaAlertStatus,
    UserRole,
)
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.live_models import (
    MatchBroadcast,
    MatchLiveSession,
    MatchRefereeAssignment,
)
from tournament_hub.infrastructure.models import Match, Tournament, User
from tournament_hub.infrastructure.production_models import (
    MatchBroadcastOverlay,
    MatchCrewHandoff,
    MatchCrewMember,
    MatchReplayMarker,
    MatchSlaAlert,
)
from tournament_hub.presentation.dependencies import (
    current_claims,
    current_user_id,
    organizer_claims,
    tournament_or_404,
)
from tournament_hub.presentation.live_schemas import BroadcastRead
from tournament_hub.presentation.production_schemas import (
    CrewHandoffCreate,
    CrewHandoffRead,
    CrewMemberRead,
    CrewMemberUpsert,
    OverlayRead,
    OverlayUpsert,
    ProductionConsoleRead,
    PublicOverlayRead,
    ReplayMarkerCreate,
    ReplayMarkerRead,
    SlaAlertAction,
    SlaAlertRead,
    SlaScanRequest,
)
from tournament_hub.presentation.realtime import hub
from tournament_hub.presentation.routes.live_matches import (
    _append_timeline,
    _assignment,
    _clock_from_session,
    _live_payload,
    _match_or_404,
)

router = APIRouter(prefix="/api/v1")
WRITABLE_CREW_ROLES = {
    MatchCrewRole.LEAD_REFEREE,
    MatchCrewRole.ASSISTANT_REFEREE,
    MatchCrewRole.PRODUCER,
}


async def _crew_member(
    session: AsyncSession,
    match_id: UUID,
    user_id: UUID,
) -> MatchCrewMember | None:
    return await session.scalar(
        select(MatchCrewMember).where(
            MatchCrewMember.match_id == match_id,
            MatchCrewMember.user_id == user_id,
        )
    )


async def _require_production_access(
    session: AsyncSession,
    match_id: UUID,
    user_id: UUID,
    claims: dict[str, object],
    *,
    writable: bool,
) -> MatchCrewRole | None:
    if claims.get("role") in {"owner", "organizer"}:
        return None
    assignment = await _assignment(session, match_id)
    if assignment is not None and assignment.referee_id == user_id:
        return MatchCrewRole.LEAD_REFEREE
    member = await _crew_member(session, match_id, user_id)
    if member is None or member.status != CrewMemberStatus.ACTIVE:
        raise HTTPException(403, "Active match crew membership required")
    if writable and member.role not in WRITABLE_CREW_ROLES:
        raise HTTPException(403, "This crew role has read-only access")
    return member.role


async def _crew_read(session: AsyncSession, member: MatchCrewMember) -> CrewMemberRead:
    user = await session.get(User, member.user_id)
    return CrewMemberRead(
        id=member.id,
        match_id=member.match_id,
        user_id=member.user_id,
        user_name=user.display_name if user is not None else "Unknown crew member",
        role=member.role,
        status=member.status,
        assigned_by_id=member.assigned_by_id,
        joined_at=member.joined_at,
        left_at=member.left_at,
        notes=member.notes,
    )


async def _handoff_read(
    session: AsyncSession,
    handoff: MatchCrewHandoff,
) -> CrewHandoffRead:
    from_user = await session.get(User, handoff.from_user_id)
    to_user = await session.get(User, handoff.to_user_id)
    return CrewHandoffRead(
        id=handoff.id,
        match_id=handoff.match_id,
        from_user_id=handoff.from_user_id,
        from_user_name=from_user.display_name if from_user is not None else "Unknown referee",
        to_user_id=handoff.to_user_id,
        to_user_name=to_user.display_name if to_user is not None else "Unknown referee",
        created_by_id=handoff.created_by_id,
        note=handoff.note,
        handed_off_at=handoff.handed_off_at,
    )


async def _crew_payload(
    session: AsyncSession,
    match_id: UUID,
) -> list[CrewMemberRead]:
    members = list(
        await session.scalars(
            select(MatchCrewMember)
            .where(MatchCrewMember.match_id == match_id)
            .order_by(MatchCrewMember.joined_at)
        )
    )
    assignment = await _assignment(session, match_id)
    result = [await _crew_read(session, member) for member in members]
    if assignment is not None and all(
        item.user_id != assignment.referee_id or item.status != CrewMemberStatus.ACTIVE
        for item in result
    ):
        referee = await session.get(User, assignment.referee_id)
        result.insert(
            0,
            CrewMemberRead(
                id=assignment.id,
                match_id=assignment.match_id,
                user_id=assignment.referee_id,
                user_name=(
                    referee.display_name if referee is not None else "Unknown referee"
                ),
                role=MatchCrewRole.LEAD_REFEREE,
                status=CrewMemberStatus.ACTIVE,
                assigned_by_id=assignment.assigned_by_id,
                joined_at=assignment.created_at,
                left_at=None,
                notes=assignment.notes,
            ),
        )
    return result


async def _ensure_crew_member(
    session: AsyncSession,
    *,
    match_id: UUID,
    user_id: UUID,
    role: MatchCrewRole,
    assigned_by_id: UUID,
    notes: str = "",
) -> MatchCrewMember:
    member = await _crew_member(session, match_id, user_id)
    if member is None:
        member = MatchCrewMember(
            match_id=match_id,
            user_id=user_id,
            role=role,
            assigned_by_id=assigned_by_id,
            notes=notes,
        )
        session.add(member)
        await session.flush()
        return member
    member.role = role
    member.status = CrewMemberStatus.ACTIVE
    member.assigned_by_id = assigned_by_id
    member.left_at = None
    if notes:
        member.notes = notes
    return member


async def _production_console(
    session: AsyncSession,
    match: Match,
) -> ProductionConsoleRead:
    handoffs = list(
        await session.scalars(
            select(MatchCrewHandoff)
            .where(MatchCrewHandoff.match_id == match.id)
            .order_by(MatchCrewHandoff.handed_off_at)
        )
    )
    markers = list(
        await session.scalars(
            select(MatchReplayMarker)
            .where(MatchReplayMarker.match_id == match.id)
            .order_by(MatchReplayMarker.offset_seconds, MatchReplayMarker.created_at)
        )
    )
    alerts = list(
        await session.scalars(
            select(MatchSlaAlert)
            .where(MatchSlaAlert.match_id == match.id)
            .order_by(MatchSlaAlert.opened_at.desc())
        )
    )
    overlay = await session.scalar(
        select(MatchBroadcastOverlay).where(MatchBroadcastOverlay.match_id == match.id)
    )
    return ProductionConsoleRead(
        live=await _live_payload(session, match),
        crew=await _crew_payload(session, match.id),
        handoffs=[await _handoff_read(session, item) for item in handoffs],
        replay_markers=[ReplayMarkerRead.model_validate(item) for item in markers],
        sla_alerts=[SlaAlertRead.model_validate(item) for item in alerts],
        overlay=OverlayRead.model_validate(overlay) if overlay is not None else None,
    )


@router.get("/matches/{match_id}/production-console", response_model=ProductionConsoleRead)
async def production_console(
    match_id: UUID,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> ProductionConsoleRead:
    match = await _match_or_404(session, match_id)
    await _require_production_access(
        session,
        match_id,
        user_id,
        claims,
        writable=False,
    )
    return await _production_console(session, match)


@router.put("/matches/{match_id}/crew/{crew_user_id}", response_model=CrewMemberRead)
async def upsert_crew_member(
    match_id: UUID,
    crew_user_id: UUID,
    payload: CrewMemberUpsert,
    _: dict[str, object] = Depends(organizer_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> CrewMemberRead:
    match = await _match_or_404(session, match_id)
    crew_user = await session.get(User, crew_user_id)
    if crew_user is None:
        raise HTTPException(404, "Crew user not found")
    if crew_user.role not in {UserRole.JUDGE, UserRole.ORGANIZER, UserRole.OWNER}:
        raise HTTPException(422, "Crew user must have judge or organizer role")

    assignment = await _assignment(session, match_id)
    if payload.role == MatchCrewRole.LEAD_REFEREE:
        if assignment is not None and assignment.referee_id != crew_user_id:
            raise HTTPException(409, "Use the handoff endpoint to replace the lead referee")
        if assignment is None:
            assignment = MatchRefereeAssignment(
                match_id=match_id,
                referee_id=crew_user_id,
                assigned_by_id=user_id,
                notes=payload.notes,
            )
            session.add(assignment)

    member = await _ensure_crew_member(
        session,
        match_id=match_id,
        user_id=crew_user_id,
        role=payload.role,
        assigned_by_id=user_id,
        notes=payload.notes,
    )
    await _append_timeline(
        session,
        match_id=match_id,
        event_type=MatchTimelineEventType.NOTE,
        created_by_id=user_id,
        note=f"Crew member assigned as {payload.role.value}",
        event_data={"crew_user_id": str(crew_user_id), "role": payload.role.value},
    )
    add_audit_log(
        session,
        action="match.crew.assigned",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={
            "match_id": match.id,
            "crew_user_id": crew_user_id,
            "role": payload.role,
        },
    )
    await session.commit()
    await session.refresh(member)
    await hub.publish(
        match.tournament_id,
        "match.crew.assigned",
        {"id": str(match.id), "crew_user_id": str(crew_user_id)},
    )
    return await _crew_read(session, member)


@router.delete("/matches/{match_id}/crew/{crew_user_id}", response_model=CrewMemberRead)
async def remove_crew_member(
    match_id: UUID,
    crew_user_id: UUID,
    _: dict[str, object] = Depends(organizer_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> CrewMemberRead:
    match = await _match_or_404(session, match_id)
    member = await _crew_member(session, match_id, crew_user_id)
    if member is None:
        raise HTTPException(404, "Crew member not found")
    assignment = await _assignment(session, match_id)
    if assignment is not None and assignment.referee_id == crew_user_id:
        raise HTTPException(409, "Handoff the lead referee before removing them")
    member.status = CrewMemberStatus.REMOVED
    member.left_at = datetime.now(UTC)
    add_audit_log(
        session,
        action="match.crew.removed",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={"match_id": match.id, "crew_user_id": crew_user_id},
    )
    await session.commit()
    await session.refresh(member)
    await hub.publish(
        match.tournament_id,
        "match.crew.removed",
        {"id": str(match.id), "crew_user_id": str(crew_user_id)},
    )
    return await _crew_read(session, member)


@router.post("/matches/{match_id}/crew/handoff", response_model=CrewHandoffRead)
async def handoff_lead_referee(
    match_id: UUID,
    payload: CrewHandoffCreate,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> CrewHandoffRead:
    match = await _match_or_404(session, match_id)
    assignment = await _assignment(session, match_id)
    if assignment is None:
        raise HTTPException(409, "Lead referee is not assigned")
    if claims.get("role") not in {"owner", "organizer"} and assignment.referee_id != user_id:
        raise HTTPException(403, "Only the lead referee or organizer can hand off")
    if payload.to_user_id == assignment.referee_id:
        raise HTTPException(409, "The target user is already the lead referee")

    target = await session.get(User, payload.to_user_id)
    if target is None:
        raise HTTPException(404, "Target referee not found")
    if target.role not in {UserRole.JUDGE, UserRole.ORGANIZER, UserRole.OWNER}:
        raise HTTPException(422, "Target user must have judge or organizer role")
    target_member = await _crew_member(session, match_id, payload.to_user_id)
    if target_member is None or target_member.status != CrewMemberStatus.ACTIVE:
        raise HTTPException(409, "Target referee must be an active crew member")

    previous_user_id = assignment.referee_id
    previous_member = await _ensure_crew_member(
        session,
        match_id=match_id,
        user_id=previous_user_id,
        role=MatchCrewRole.ASSISTANT_REFEREE,
        assigned_by_id=user_id,
    )
    previous_member.status = CrewMemberStatus.HANDED_OFF
    previous_member.left_at = datetime.now(UTC)
    target_member.role = MatchCrewRole.LEAD_REFEREE
    target_member.status = CrewMemberStatus.ACTIVE
    target_member.left_at = None
    assignment.referee_id = payload.to_user_id
    assignment.assigned_by_id = user_id
    if payload.note:
        assignment.notes = payload.note

    handoff = MatchCrewHandoff(
        match_id=match_id,
        from_user_id=previous_user_id,
        to_user_id=payload.to_user_id,
        created_by_id=user_id,
        note=payload.note,
    )
    session.add(handoff)
    await session.flush()
    await _append_timeline(
        session,
        match_id=match_id,
        event_type=MatchTimelineEventType.HANDOFF,
        created_by_id=user_id,
        note=payload.note or "Lead referee handoff",
        event_data={
            "from_user_id": str(previous_user_id),
            "to_user_id": str(payload.to_user_id),
        },
    )
    add_audit_log(
        session,
        action="match.crew.handoff",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={
            "match_id": match.id,
            "from_user_id": previous_user_id,
            "to_user_id": payload.to_user_id,
        },
    )
    await session.commit()
    await session.refresh(handoff)
    await hub.publish(
        match.tournament_id,
        "match.crew.handoff",
        {"id": str(match.id), "to_user_id": str(payload.to_user_id)},
    )
    return await _handoff_read(session, handoff)


@router.get("/matches/{match_id}/replay-markers", response_model=list[ReplayMarkerRead])
async def list_replay_markers(
    match_id: UUID,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[MatchReplayMarker]:
    await _match_or_404(session, match_id)
    await _require_production_access(
        session,
        match_id,
        user_id,
        claims,
        writable=False,
    )
    return list(
        await session.scalars(
            select(MatchReplayMarker)
            .where(MatchReplayMarker.match_id == match_id)
            .order_by(MatchReplayMarker.offset_seconds, MatchReplayMarker.created_at)
        )
    )


@router.post(
    "/matches/{match_id}/replay-markers",
    response_model=ReplayMarkerRead,
    status_code=201,
)
async def create_replay_marker(
    match_id: UUID,
    payload: ReplayMarkerCreate,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> MatchReplayMarker:
    match = await _match_or_404(session, match_id)
    await _require_production_access(
        session,
        match_id,
        user_id,
        claims,
        writable=True,
    )
    live = await session.scalar(
        select(MatchLiveSession).where(MatchLiveSession.match_id == match_id)
    )
    clock = _clock_from_session(live)
    active_seconds = current_marker_offset(clock)
    offset_seconds = (
        active_seconds if payload.offset_seconds is None else payload.offset_seconds
    )
    try:
        validate_marker_offset(offset_seconds, active_seconds)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    marker = MatchReplayMarker(
        match_id=match_id,
        marker_type=payload.marker_type,
        label=payload.label,
        offset_seconds=offset_seconds,
        map_number=payload.map_number,
        created_by_id=user_id,
        is_public=payload.is_public,
        marker_data=payload.marker_data,
    )
    session.add(marker)
    await session.flush()
    await _append_timeline(
        session,
        match_id=match_id,
        event_type=MatchTimelineEventType.REPLAY_MARKER,
        created_by_id=user_id,
        note=payload.label,
        event_data={
            "marker_id": str(marker.id),
            "offset_seconds": offset_seconds,
            "marker_type": payload.marker_type.value,
        },
    )
    add_audit_log(
        session,
        action="match.replay_marker.created",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={"match_id": match.id, "marker_id": marker.id},
    )
    await session.commit()
    await session.refresh(marker)
    await hub.publish(
        match.tournament_id,
        "match.replay_marker.created",
        {"id": str(match.id), "marker_id": str(marker.id)},
    )
    return marker


@router.get(
    "/public/matches/{match_id}/replay-markers",
    response_model=list[ReplayMarkerRead],
)
async def public_replay_markers(
    match_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> list[MatchReplayMarker]:
    await _match_or_404(session, match_id)
    return list(
        await session.scalars(
            select(MatchReplayMarker)
            .where(
                MatchReplayMarker.match_id == match_id,
                MatchReplayMarker.is_public.is_(True),
            )
            .order_by(MatchReplayMarker.offset_seconds, MatchReplayMarker.created_at)
        )
    )


@router.post("/matches/{match_id}/sla/scan", response_model=list[SlaAlertRead])
async def scan_match_sla(
    match_id: UUID,
    payload: SlaScanRequest,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[MatchSlaAlert]:
    match = await _match_or_404(session, match_id)
    await _require_production_access(
        session,
        match_id,
        user_id,
        claims,
        writable=True,
    )
    live = await session.scalar(
        select(MatchLiveSession).where(MatchLiveSession.match_id == match_id)
    )
    broadcast = await session.scalar(
        select(MatchBroadcast).where(MatchBroadcast.match_id == match_id)
    )
    clock = _clock_from_session(live)
    policy = SlaPolicy(**payload.model_dump())
    violations = evaluate_sla(
        SlaSnapshot(
            now=datetime.now(UTC),
            scheduled_at=match.scheduled_at,
            check_in_deadline=match.check_in_deadline,
            participant_a_checked_in=match.participant_a_checked_in,
            participant_b_checked_in=match.participant_b_checked_in,
            live_state=clock.state,
            live_started_at=clock.started_at,
            paused_at=clock.paused_at,
            broadcast_status=broadcast.status if broadcast is not None else None,
        ),
        policy,
    )
    active_alerts = list(
        await session.scalars(
            select(MatchSlaAlert).where(
                MatchSlaAlert.match_id == match_id,
                MatchSlaAlert.status.in_(
                    {SlaAlertStatus.OPEN, SlaAlertStatus.ACKNOWLEDGED}
                ),
            )
        )
    )
    active_by_kind = {item.kind: item for item in active_alerts}
    violation_kinds = {item.kind for item in violations}
    now = datetime.now(UTC)

    for violation in violations:
        alert = active_by_kind.get(violation.kind)
        if alert is None:
            alert = MatchSlaAlert(
                match_id=match_id,
                kind=violation.kind,
                threshold_seconds=violation.threshold_seconds,
                observed_seconds=violation.observed_seconds,
                severity=violation.severity,
                message=violation.message,
            )
            session.add(alert)
            await session.flush()
            await _append_timeline(
                session,
                match_id=match_id,
                event_type=MatchTimelineEventType.SLA_ALERT,
                created_by_id=user_id,
                note=violation.message,
                event_data={
                    "alert_id": str(alert.id),
                    "kind": violation.kind.value,
                    "severity": violation.severity,
                },
            )
            active_by_kind[violation.kind] = alert
        else:
            alert.threshold_seconds = violation.threshold_seconds
            alert.observed_seconds = violation.observed_seconds
            alert.severity = violation.severity
            alert.message = violation.message

    for alert in active_alerts:
        if alert.kind not in violation_kinds:
            alert.status = SlaAlertStatus.RESOLVED
            alert.resolved_at = now
            alert.resolved_by_id = user_id
            alert.resolution_note = "Condition cleared by SLA scan"

    add_audit_log(
        session,
        action="match.sla.scanned",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={"match_id": match.id, "violations": len(violations)},
    )
    await session.commit()
    await hub.publish(
        match.tournament_id,
        "match.sla.scanned",
        {"id": str(match.id), "violations": len(violations)},
    )
    return list(
        await session.scalars(
            select(MatchSlaAlert)
            .where(MatchSlaAlert.match_id == match_id)
            .order_by(MatchSlaAlert.opened_at.desc())
        )
    )


@router.get(
    "/tournaments/{tournament_id}/sla-alerts",
    response_model=list[SlaAlertRead],
)
async def tournament_sla_alerts(
    tournament_id: UUID,
    _: dict[str, object] = Depends(organizer_claims),
    session: AsyncSession = Depends(get_session),
) -> list[MatchSlaAlert]:
    await tournament_or_404(session, tournament_id)
    match_ids = list(
        await session.scalars(select(Match.id).where(Match.tournament_id == tournament_id))
    )
    if not match_ids:
        return []
    return list(
        await session.scalars(
            select(MatchSlaAlert)
            .where(MatchSlaAlert.match_id.in_(match_ids))
            .order_by(MatchSlaAlert.opened_at.desc())
        )
    )


async def _change_alert_status(
    *,
    alert_id: UUID,
    target_status: SlaAlertStatus,
    payload: SlaAlertAction,
    claims: dict[str, object],
    user_id: UUID,
    session: AsyncSession,
) -> MatchSlaAlert:
    alert = await session.get(MatchSlaAlert, alert_id)
    if alert is None:
        raise HTTPException(404, "SLA alert not found")
    match = await _match_or_404(session, alert.match_id)
    await _require_production_access(
        session,
        match.id,
        user_id,
        claims,
        writable=True,
    )
    now = datetime.now(UTC)
    if target_status == SlaAlertStatus.ACKNOWLEDGED:
        if alert.status == SlaAlertStatus.RESOLVED:
            raise HTTPException(409, "Resolved alert cannot be acknowledged")
        alert.status = SlaAlertStatus.ACKNOWLEDGED
        alert.acknowledged_at = now
        alert.acknowledged_by_id = user_id
    else:
        alert.status = SlaAlertStatus.RESOLVED
        alert.resolved_at = now
        alert.resolved_by_id = user_id
        alert.resolution_note = payload.note
    add_audit_log(
        session,
        action=f"match.sla.{target_status.value}",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={"match_id": match.id, "alert_id": alert.id},
    )
    await session.commit()
    await session.refresh(alert)
    await hub.publish(
        match.tournament_id,
        f"match.sla.{target_status.value}",
        {"id": str(match.id), "alert_id": str(alert.id)},
    )
    return alert


@router.post("/sla-alerts/{alert_id}/acknowledge", response_model=SlaAlertRead)
async def acknowledge_sla_alert(
    alert_id: UUID,
    payload: SlaAlertAction,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> MatchSlaAlert:
    return await _change_alert_status(
        alert_id=alert_id,
        target_status=SlaAlertStatus.ACKNOWLEDGED,
        payload=payload,
        claims=claims,
        user_id=user_id,
        session=session,
    )


@router.post("/sla-alerts/{alert_id}/resolve", response_model=SlaAlertRead)
async def resolve_sla_alert(
    alert_id: UUID,
    payload: SlaAlertAction,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> MatchSlaAlert:
    return await _change_alert_status(
        alert_id=alert_id,
        target_status=SlaAlertStatus.RESOLVED,
        payload=payload,
        claims=claims,
        user_id=user_id,
        session=session,
    )


@router.put("/matches/{match_id}/overlay", response_model=OverlayRead)
async def upsert_match_overlay(
    match_id: UUID,
    payload: OverlayUpsert,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> MatchBroadcastOverlay:
    match = await _match_or_404(session, match_id)
    await _require_production_access(
        session,
        match_id,
        user_id,
        claims,
        writable=True,
    )
    overlay = await session.scalar(
        select(MatchBroadcastOverlay).where(MatchBroadcastOverlay.match_id == match_id)
    )
    if overlay is None:
        overlay = MatchBroadcastOverlay(
            match_id=match_id,
            slug=payload.slug or f"match-{match_id.hex[:16]}",
        )
        session.add(overlay)
    elif payload.slug is not None:
        overlay.slug = payload.slug
    overlay.title = payload.title
    overlay.subtitle = payload.subtitle
    overlay.theme = payload.theme
    overlay.show_score = payload.show_score
    overlay.show_timer = payload.show_timer
    overlay.show_timeline = payload.show_timeline
    overlay.sponsor_text = payload.sponsor_text
    overlay.updated_by_id = user_id
    add_audit_log(
        session,
        action="match.overlay.updated",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={"match_id": match.id, "slug": overlay.slug},
    )
    try:
        await session.commit()
    except Exception as exc:
        await session.rollback()
        raise HTTPException(409, "Overlay slug is already in use") from exc
    await session.refresh(overlay)
    await hub.publish(
        match.tournament_id,
        "match.overlay.updated",
        {"id": str(match.id), "slug": overlay.slug},
    )
    return overlay


async def _public_overlay_payload(
    session: AsyncSession,
    overlay: MatchBroadcastOverlay,
) -> PublicOverlayRead:
    match = await _match_or_404(session, overlay.match_id)
    live_payload = await _live_payload(session, match)
    markers = list(
        await session.scalars(
            select(MatchReplayMarker)
            .where(
                MatchReplayMarker.match_id == match.id,
                MatchReplayMarker.is_public.is_(True),
            )
            .order_by(MatchReplayMarker.offset_seconds)
        )
    )
    return PublicOverlayRead(
        match_id=match.id,
        slug=overlay.slug,
        title=overlay.title,
        subtitle=overlay.subtitle,
        theme=overlay.theme,
        sponsor_text=overlay.sponsor_text,
        show_score=overlay.show_score,
        show_timer=overlay.show_timer,
        show_timeline=overlay.show_timeline,
        participant_a_name=live_payload.participant_a_name,
        participant_a_tag=live_payload.participant_a_tag,
        participant_b_name=live_payload.participant_b_name,
        participant_b_tag=live_payload.participant_b_tag,
        score_a=match.score_a,
        score_b=match.score_b,
        match_status=match.status.value,
        live_state=live_payload.session.state,
        active_duration_seconds=live_payload.session.active_duration_seconds,
        broadcast_status=(
            live_payload.broadcast.status if live_payload.broadcast is not None else None
        ),
        broadcast=(
            BroadcastRead.model_validate(live_payload.broadcast)
            if live_payload.broadcast is not None
            else None
        ),
        replay_markers=[ReplayMarkerRead.model_validate(item) for item in markers],
    )


@router.get("/public/matches/{match_id}/overlay", response_model=PublicOverlayRead)
async def public_match_overlay(
    match_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> PublicOverlayRead:
    overlay = await session.scalar(
        select(MatchBroadcastOverlay).where(MatchBroadcastOverlay.match_id == match_id)
    )
    if overlay is None:
        raise HTTPException(404, "Broadcast overlay not configured")
    return await _public_overlay_payload(session, overlay)


@router.get("/public/overlays/{slug}", response_model=PublicOverlayRead)
async def public_overlay_by_slug(
    slug: str,
    session: AsyncSession = Depends(get_session),
) -> PublicOverlayRead:
    overlay = await session.scalar(
        select(MatchBroadcastOverlay).where(MatchBroadcastOverlay.slug == slug.lower())
    )
    if overlay is None:
        raise HTTPException(404, "Broadcast overlay not found")
    return await _public_overlay_payload(session, overlay)


@router.websocket("/public/matches/{match_id}/ws")
async def public_match_socket(
    websocket: WebSocket,
    match_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> None:
    if await session.get(Match, match_id) is None:
        await websocket.close(code=4404)
        return
    await hub.connect_match(match_id, websocket)
    await websocket.send_json(
        {"event": "match.connected", "payload": {"id": str(match_id)}}
    )
    try:
        while True:
            message = await websocket.receive_text()
            if message == "ping":
                await websocket.send_json({"event": "pong", "payload": {}})
    except WebSocketDisconnect:
        hub.disconnect_match(match_id, websocket)
    finally:
        hub.disconnect_match(match_id, websocket)
