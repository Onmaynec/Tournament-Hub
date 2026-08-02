from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.audit import add_audit_log
from tournament_hub.application.live_matches import active_duration_seconds
from tournament_hub.application.reliability import (
    DestinationCandidate,
    ProductionReportMetrics,
    choose_failover_destination,
    clip_window,
    production_health_grade,
    production_summary,
)
from tournament_hub.domain.enums import (
    BroadcastDestinationStatus,
    BroadcastStatus,
    ClipExportStatus,
    MatchLiveState,
    MatchStatus,
    MatchTimelineEventType,
    VodSyncStatus,
)
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.live_models import (
    MatchBroadcast,
    MatchLiveSession,
    MatchTimelineEvent,
)
from tournament_hub.infrastructure.models import Match
from tournament_hub.infrastructure.production_models import (
    MatchBroadcastOverlay,
    MatchCrewHandoff,
    MatchCrewMember,
    MatchReplayMarker,
    MatchSlaAlert,
)
from tournament_hub.infrastructure.reliability_models import (
    MatchBroadcastDestination,
    MatchClipExport,
    MatchOverlayBinding,
    MatchProductionReport,
    MatchVodAsset,
    TournamentOverlayTemplate,
)
from tournament_hub.presentation.dependencies import (
    current_claims,
    current_user_id,
    organizer_claims,
    tournament_or_404,
)
from tournament_hub.presentation.realtime import hub
from tournament_hub.presentation.reliability_schemas import (
    BrandedOverlayRead,
    BroadcastDestinationCreate,
    BroadcastDestinationHealthUpdate,
    BroadcastDestinationRead,
    BroadcastFailoverRead,
    BroadcastFailoverRequest,
    ClipExportCreate,
    ClipExportRead,
    ClipExportUpdate,
    OverlayBindingCreate,
    OverlayBindingRead,
    OverlayTemplateRead,
    OverlayTemplateUpsert,
    ProductionReportRead,
    PublicBroadcastDestinationRead,
    ReliabilityConsoleRead,
    VodAssetRead,
    VodAssetSync,
)
from tournament_hub.presentation.routes.live_matches import (
    _clock_from_session,
    _live_payload,
    _match_or_404,
)
from tournament_hub.presentation.routes.production import _require_production_access

router = APIRouter(prefix="/api/v1")
INCIDENT_TYPES = {
    MatchTimelineEventType.WARNING,
    MatchTimelineEventType.PENALTY,
    MatchTimelineEventType.TECHNICAL_ISSUE,
}
TERMINAL_MATCH_STATUSES = {
    MatchStatus.COMPLETED,
    MatchStatus.TECHNICAL_WIN,
    MatchStatus.CANCELLED,
}


async def _destination_or_404(
    session: AsyncSession,
    destination_id: UUID,
) -> MatchBroadcastDestination:
    destination = await session.get(MatchBroadcastDestination, destination_id)
    if destination is None:
        raise HTTPException(404, "Broadcast destination not found")
    return destination


async def _destination_rows(
    session: AsyncSession,
    match_id: UUID,
) -> list[MatchBroadcastDestination]:
    return list(
        await session.scalars(
            select(MatchBroadcastDestination)
            .where(MatchBroadcastDestination.match_id == match_id)
            .order_by(
                MatchBroadcastDestination.is_primary.desc(),
                MatchBroadcastDestination.priority,
                MatchBroadcastDestination.created_at,
            )
        )
    )


async def _primary_destination(
    session: AsyncSession,
    match_id: UUID,
) -> MatchBroadcastDestination | None:
    return await session.scalar(
        select(MatchBroadcastDestination).where(
            MatchBroadcastDestination.match_id == match_id,
            MatchBroadcastDestination.is_primary.is_(True),
        )
    )


async def _sync_legacy_broadcast(
    session: AsyncSession,
    destination: MatchBroadcastDestination,
) -> None:
    broadcast = await session.scalar(
        select(MatchBroadcast).where(MatchBroadcast.match_id == destination.match_id)
    )
    if broadcast is None:
        broadcast = MatchBroadcast(
            match_id=destination.match_id,
            stream_url=destination.stream_url,
        )
        session.add(broadcast)
    broadcast.platform = destination.platform
    broadcast.stream_url = destination.stream_url
    broadcast.status = BroadcastStatus.LIVE
    broadcast.started_at = broadcast.started_at or datetime.now(UTC)
    broadcast.ended_at = None


async def _activate_destination(
    session: AsyncSession,
    *,
    match: Match,
    selected: MatchBroadcastDestination,
    previous: MatchBroadcastDestination | None,
    user_id: UUID,
    note: str,
    automatic: bool,
) -> BroadcastFailoverRead:
    destinations = await _destination_rows(session, match.id)
    for item in destinations:
        item.is_primary = item.id == selected.id
        if item.id != selected.id and item.status == BroadcastDestinationStatus.LIVE:
            item.status = BroadcastDestinationStatus.STANDBY
    if previous is not None and previous.id != selected.id:
        previous.is_primary = False
        if automatic:
            previous.status = BroadcastDestinationStatus.FAILED
    selected.is_primary = True
    selected.is_enabled = True
    selected.status = BroadcastDestinationStatus.LIVE
    selected.last_health_at = datetime.now(UTC)
    await _sync_legacy_broadcast(session, selected)
    add_audit_log(
        session,
        action="match.broadcast.failover",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={
            "match_id": match.id,
            "previous_destination_id": previous.id if previous is not None else None,
            "destination_id": selected.id,
            "automatic": automatic,
            "note": note,
        },
    )
    await session.commit()
    await session.refresh(selected)
    await hub.publish(
        match.tournament_id,
        "match.broadcast.failover",
        {
            "id": str(match.id),
            "destination_id": str(selected.id),
            "automatic": automatic,
        },
    )
    return BroadcastFailoverRead(
        previous_destination_id=previous.id if previous is not None else None,
        active_destination=BroadcastDestinationRead.model_validate(selected),
        automatic=automatic,
    )


@router.get(
    "/matches/{match_id}/reliability-console",
    response_model=ReliabilityConsoleRead,
)
async def reliability_console(
    match_id: UUID,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> ReliabilityConsoleRead:
    await _match_or_404(session, match_id)
    await _require_production_access(
        session,
        match_id,
        user_id,
        claims,
        writable=False,
    )
    destinations = await _destination_rows(session, match_id)
    vod_assets = list(
        await session.scalars(
            select(MatchVodAsset)
            .where(MatchVodAsset.match_id == match_id)
            .order_by(MatchVodAsset.created_at.desc())
        )
    )
    clips = list(
        await session.scalars(
            select(MatchClipExport)
            .where(MatchClipExport.match_id == match_id)
            .order_by(MatchClipExport.created_at.desc())
        )
    )
    binding = await session.scalar(
        select(MatchOverlayBinding).where(MatchOverlayBinding.match_id == match_id)
    )
    template = (
        await session.get(TournamentOverlayTemplate, binding.template_id)
        if binding is not None
        else None
    )
    report = await session.scalar(
        select(MatchProductionReport)
        .where(MatchProductionReport.match_id == match_id)
        .order_by(MatchProductionReport.version.desc())
        .limit(1)
    )
    return ReliabilityConsoleRead(
        destinations=[BroadcastDestinationRead.model_validate(item) for item in destinations],
        vod_assets=[VodAssetRead.model_validate(item) for item in vod_assets],
        clip_exports=[ClipExportRead.model_validate(item) for item in clips],
        overlay_template=(
            OverlayTemplateRead.model_validate(template) if template is not None else None
        ),
        latest_report=(
            ProductionReportRead.model_validate(report) if report is not None else None
        ),
    )


@router.post(
    "/matches/{match_id}/broadcast-destinations",
    response_model=BroadcastDestinationRead,
    status_code=201,
)
async def create_broadcast_destination(
    match_id: UUID,
    payload: BroadcastDestinationCreate,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> MatchBroadcastDestination:
    match = await _match_or_404(session, match_id)
    await _require_production_access(
        session,
        match_id,
        user_id,
        claims,
        writable=True,
    )
    existing = await session.scalar(
        select(MatchBroadcastDestination).where(
            MatchBroadcastDestination.match_id == match_id,
            MatchBroadcastDestination.label == payload.label,
        )
    )
    if existing is not None:
        raise HTTPException(409, "A destination with this label already exists")
    if payload.is_primary:
        for item in await _destination_rows(session, match_id):
            item.is_primary = False
            if item.status == BroadcastDestinationStatus.LIVE:
                item.status = BroadcastDestinationStatus.STANDBY
    destination = MatchBroadcastDestination(
        match_id=match_id,
        platform=payload.platform,
        label=payload.label,
        stream_url=payload.stream_url,
        priority=payload.priority,
        status=payload.status,
        is_enabled=payload.is_enabled,
        is_primary=payload.is_primary,
        health_score=100,
        destination_data=payload.destination_data,
        created_by_id=user_id,
    )
    session.add(destination)
    await session.flush()
    if destination.is_primary and destination.status == BroadcastDestinationStatus.LIVE:
        await _sync_legacy_broadcast(session, destination)
    add_audit_log(
        session,
        action="match.broadcast.destination.created",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={"match_id": match.id, "destination_id": destination.id},
    )
    await session.commit()
    await session.refresh(destination)
    await hub.publish(
        match.tournament_id,
        "match.broadcast.destination.created",
        {"id": str(match.id), "destination_id": str(destination.id)},
    )
    return destination


@router.put(
    "/broadcast-destinations/{destination_id}/health",
    response_model=BroadcastDestinationRead,
)
async def update_destination_health(
    destination_id: UUID,
    payload: BroadcastDestinationHealthUpdate,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> MatchBroadcastDestination:
    destination = await _destination_or_404(session, destination_id)
    match = await _match_or_404(session, destination.match_id)
    await _require_production_access(
        session,
        match.id,
        user_id,
        claims,
        writable=True,
    )
    destination.status = payload.status
    destination.health_score = payload.health_score
    destination.last_health_at = datetime.now(UTC)
    if payload.status == BroadcastDestinationStatus.FAILED:
        destination.last_failure_at = datetime.now(UTC)
        destination.failure_count += 1
    await session.flush()

    if (
        destination.is_primary
        and payload.auto_failover
        and (
            payload.status == BroadcastDestinationStatus.FAILED
            or payload.health_score == 0
        )
    ):
        rows = await _destination_rows(session, match.id)
        candidate = choose_failover_destination(
            [
                DestinationCandidate(
                    id=item.id,
                    priority=item.priority,
                    status=item.status,
                    enabled=item.is_enabled,
                    health_score=item.health_score,
                )
                for item in rows
            ],
            exclude_id=destination.id,
        )
        if candidate is not None:
            selected = await _destination_or_404(session, candidate.id)
            await _activate_destination(
                session,
                match=match,
                selected=selected,
                previous=destination,
                user_id=user_id,
                note=payload.note or "Automatic failover after health failure",
                automatic=True,
            )
            await session.refresh(destination)
            return destination

    add_audit_log(
        session,
        action="match.broadcast.destination.health",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={
            "match_id": match.id,
            "destination_id": destination.id,
            "status": payload.status,
            "health_score": payload.health_score,
        },
    )
    await session.commit()
    await session.refresh(destination)
    await hub.publish(
        match.tournament_id,
        "match.broadcast.destination.health",
        {
            "id": str(match.id),
            "destination_id": str(destination.id),
            "status": destination.status,
        },
    )
    return destination


@router.post(
    "/matches/{match_id}/broadcast-failover",
    response_model=BroadcastFailoverRead,
)
async def failover_broadcast(
    match_id: UUID,
    payload: BroadcastFailoverRequest,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> BroadcastFailoverRead:
    match = await _match_or_404(session, match_id)
    await _require_production_access(
        session,
        match_id,
        user_id,
        claims,
        writable=True,
    )
    previous = await _primary_destination(session, match_id)
    rows = await _destination_rows(session, match_id)
    if payload.destination_id is not None:
        selected = await _destination_or_404(session, payload.destination_id)
        if selected.match_id != match_id:
            raise HTTPException(409, "Destination belongs to another match")
        if not selected.is_enabled or selected.health_score <= 0:
            raise HTTPException(409, "Destination is disabled or unhealthy")
    else:
        candidate = choose_failover_destination(
            [
                DestinationCandidate(
                    id=item.id,
                    priority=item.priority,
                    status=item.status,
                    enabled=item.is_enabled,
                    health_score=item.health_score,
                )
                for item in rows
            ],
            exclude_id=previous.id if previous is not None else None,
        )
        if candidate is None:
            raise HTTPException(409, "No healthy failover destination is available")
        selected = await _destination_or_404(session, candidate.id)
    return await _activate_destination(
        session,
        match=match,
        selected=selected,
        previous=previous,
        user_id=user_id,
        note=payload.note or "Manual broadcast failover",
        automatic=False,
    )


@router.get("/matches/{match_id}/vod-assets", response_model=list[VodAssetRead])
async def list_vod_assets(
    match_id: UUID,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[MatchVodAsset]:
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
            select(MatchVodAsset)
            .where(MatchVodAsset.match_id == match_id)
            .order_by(MatchVodAsset.created_at.desc())
        )
    )


@router.post("/matches/{match_id}/vod-assets/sync", response_model=VodAssetRead)
async def sync_vod_asset(
    match_id: UUID,
    payload: VodAssetSync,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> MatchVodAsset:
    match = await _match_or_404(session, match_id)
    await _require_production_access(
        session,
        match_id,
        user_id,
        claims,
        writable=True,
    )
    asset = await session.scalar(
        select(MatchVodAsset).where(
            MatchVodAsset.match_id == match_id,
            MatchVodAsset.provider == payload.provider,
            MatchVodAsset.external_id == payload.external_id,
        )
    )
    if asset is None:
        asset = MatchVodAsset(
            match_id=match_id,
            provider=payload.provider,
            external_id=payload.external_id,
            vod_url=payload.vod_url,
            created_by_id=user_id,
        )
        session.add(asset)
    asset.vod_url = payload.vod_url
    asset.title = payload.title
    asset.duration_seconds = payload.duration_seconds
    asset.sync_status = payload.sync_status
    asset.synced_at = datetime.now(UTC) if payload.sync_status == VodSyncStatus.SYNCED else None
    asset.sync_error = payload.sync_error
    asset.provider_data = payload.provider_data
    add_audit_log(
        session,
        action="match.vod.synced",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={
            "match_id": match.id,
            "provider": payload.provider,
            "external_id": payload.external_id,
            "status": payload.sync_status,
        },
    )
    await session.commit()
    await session.refresh(asset)
    await hub.publish(
        match.tournament_id,
        "match.vod.synced",
        {"id": str(match.id), "vod_asset_id": str(asset.id)},
    )
    return asset


@router.post(
    "/matches/{match_id}/clip-exports",
    response_model=ClipExportRead,
    status_code=201,
)
async def create_clip_export(
    match_id: UUID,
    payload: ClipExportCreate,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> MatchClipExport:
    match = await _match_or_404(session, match_id)
    await _require_production_access(
        session,
        match_id,
        user_id,
        claims,
        writable=True,
    )
    marker = await session.get(MatchReplayMarker, payload.marker_id)
    asset = await session.get(MatchVodAsset, payload.vod_asset_id)
    if marker is None or marker.match_id != match_id:
        raise HTTPException(404, "Replay marker not found for this match")
    if asset is None or asset.match_id != match_id:
        raise HTTPException(404, "VOD asset not found for this match")
    if asset.sync_status != VodSyncStatus.SYNCED:
        raise HTTPException(409, "VOD asset is not synchronized")
    try:
        start_seconds, end_seconds = clip_window(
            marker.offset_seconds,
            asset.duration_seconds,
            pre_roll_seconds=payload.pre_roll_seconds,
            post_roll_seconds=payload.post_roll_seconds,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    clip = MatchClipExport(
        match_id=match_id,
        marker_id=marker.id,
        vod_asset_id=asset.id,
        start_seconds=start_seconds,
        end_seconds=end_seconds,
        requested_by_id=user_id,
    )
    session.add(clip)
    add_audit_log(
        session,
        action="match.clip.queued",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={"match_id": match.id, "marker_id": marker.id},
    )
    await session.commit()
    await session.refresh(clip)
    await hub.publish(
        match.tournament_id,
        "match.clip.queued",
        {"id": str(match.id), "clip_id": str(clip.id)},
    )
    return clip


@router.put("/clip-exports/{clip_id}", response_model=ClipExportRead)
async def update_clip_export(
    clip_id: UUID,
    payload: ClipExportUpdate,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> MatchClipExport:
    clip = await session.get(MatchClipExport, clip_id)
    if clip is None:
        raise HTTPException(404, "Clip export not found")
    match = await _match_or_404(session, clip.match_id)
    await _require_production_access(
        session,
        match.id,
        user_id,
        claims,
        writable=True,
    )
    clip.status = payload.status
    clip.clip_url = payload.clip_url
    clip.provider_job_id = payload.provider_job_id
    clip.error = payload.error
    clip.completed_at = (
        datetime.now(UTC)
        if payload.status in {ClipExportStatus.READY, ClipExportStatus.FAILED}
        else None
    )
    add_audit_log(
        session,
        action="match.clip.updated",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={"match_id": match.id, "clip_id": clip.id, "status": payload.status},
    )
    await session.commit()
    await session.refresh(clip)
    await hub.publish(
        match.tournament_id,
        "match.clip.updated",
        {"id": str(match.id), "clip_id": str(clip.id), "status": clip.status},
    )
    return clip


@router.get(
    "/tournaments/{tournament_id}/overlay-templates",
    response_model=list[OverlayTemplateRead],
)
async def list_overlay_templates(
    tournament_id: UUID,
    _: dict[str, object] = Depends(organizer_claims),
    session: AsyncSession = Depends(get_session),
) -> list[TournamentOverlayTemplate]:
    await tournament_or_404(session, tournament_id)
    return list(
        await session.scalars(
            select(TournamentOverlayTemplate)
            .where(TournamentOverlayTemplate.tournament_id == tournament_id)
            .order_by(
                TournamentOverlayTemplate.is_default.desc(),
                TournamentOverlayTemplate.name,
            )
        )
    )


@router.post(
    "/tournaments/{tournament_id}/overlay-templates",
    response_model=OverlayTemplateRead,
    status_code=201,
)
async def create_overlay_template(
    tournament_id: UUID,
    payload: OverlayTemplateUpsert,
    _: dict[str, object] = Depends(organizer_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> TournamentOverlayTemplate:
    await tournament_or_404(session, tournament_id)
    existing = await session.scalar(
        select(TournamentOverlayTemplate).where(
            TournamentOverlayTemplate.tournament_id == tournament_id,
            TournamentOverlayTemplate.slug == payload.slug,
        )
    )
    if existing is not None:
        raise HTTPException(409, "Overlay template slug already exists")
    if payload.is_default:
        templates = list(
            await session.scalars(
                select(TournamentOverlayTemplate).where(
                    TournamentOverlayTemplate.tournament_id == tournament_id
                )
            )
        )
        for item in templates:
            item.is_default = False
    template = TournamentOverlayTemplate(
        tournament_id=tournament_id,
        name=payload.name,
        slug=payload.slug,
        theme=payload.theme,
        layout=payload.layout,
        primary_color=payload.primary_color,
        accent_color=payload.accent_color,
        text_color=payload.text_color,
        logo_url=payload.logo_url,
        sponsor_text=payload.sponsor_text,
        is_default=payload.is_default,
        created_by_id=user_id,
    )
    session.add(template)
    add_audit_log(
        session,
        action="tournament.overlay_template.created",
        actor_id=user_id,
        tournament_id=tournament_id,
        details={"template_id": template.id, "slug": template.slug},
    )
    await session.commit()
    await session.refresh(template)
    return template


@router.put(
    "/matches/{match_id}/overlay-template",
    response_model=OverlayBindingRead,
)
async def bind_overlay_template(
    match_id: UUID,
    payload: OverlayBindingCreate,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> OverlayBindingRead:
    match = await _match_or_404(session, match_id)
    await _require_production_access(
        session,
        match_id,
        user_id,
        claims,
        writable=True,
    )
    template = await session.get(TournamentOverlayTemplate, payload.template_id)
    if template is None or template.tournament_id != match.tournament_id:
        raise HTTPException(404, "Overlay template not found for this tournament")
    binding = await session.scalar(
        select(MatchOverlayBinding).where(MatchOverlayBinding.match_id == match_id)
    )
    if binding is None:
        binding = MatchOverlayBinding(
            match_id=match_id,
            template_id=template.id,
            updated_by_id=user_id,
        )
        session.add(binding)
    else:
        binding.template_id = template.id
        binding.updated_by_id = user_id
    add_audit_log(
        session,
        action="match.overlay_template.bound",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={"match_id": match.id, "template_id": template.id},
    )
    await session.commit()
    await hub.publish(
        match.tournament_id,
        "match.overlay_template.bound",
        {"id": str(match.id), "template_id": str(template.id)},
    )
    return OverlayBindingRead(
        match_id=match.id,
        template=OverlayTemplateRead.model_validate(template),
    )


@router.get(
    "/public/overlays/{slug}/render",
    response_model=BrandedOverlayRead,
)
async def public_branded_overlay(
    slug: str,
    session: AsyncSession = Depends(get_session),
) -> BrandedOverlayRead:
    overlay = await session.scalar(
        select(MatchBroadcastOverlay).where(MatchBroadcastOverlay.slug == slug)
    )
    if overlay is None:
        raise HTTPException(404, "Overlay not found")
    match = await _match_or_404(session, overlay.match_id)
    live = await _live_payload(session, match)
    binding = await session.scalar(
        select(MatchOverlayBinding).where(MatchOverlayBinding.match_id == match.id)
    )
    template = (
        await session.get(TournamentOverlayTemplate, binding.template_id)
        if binding is not None
        else None
    )
    primary = await _primary_destination(session, match.id)
    return BrandedOverlayRead(
        match_id=match.id,
        overlay_slug=overlay.slug,
        template=(
            OverlayTemplateRead.model_validate(template) if template is not None else None
        ),
        title=overlay.title,
        subtitle=overlay.subtitle,
        sponsor_text=(template.sponsor_text if template is not None else overlay.sponsor_text),
        participant_a_name=live.participant_a_name,
        participant_a_tag=live.participant_a_tag,
        participant_b_name=live.participant_b_name,
        participant_b_tag=live.participant_b_tag,
        score_a=match.score_a,
        score_b=match.score_b,
        live_state=live.session.state.value,
        active_duration_seconds=live.session.active_duration_seconds,
        primary_destination=(
            PublicBroadcastDestinationRead.model_validate(primary)
            if primary is not None
            else None
        ),
    )


async def _report_metrics(
    session: AsyncSession,
    match: Match,
) -> tuple[ProductionReportMetrics, dict[str, object]]:
    live = await session.scalar(
        select(MatchLiveSession).where(MatchLiveSession.match_id == match.id)
    )
    clock = _clock_from_session(live)
    destinations = await _destination_rows(session, match.id)
    clips = list(
        await session.scalars(
            select(MatchClipExport).where(MatchClipExport.match_id == match.id)
        )
    )
    incidents = int(
        await session.scalar(
            select(func.count(MatchTimelineEvent.id)).where(
                MatchTimelineEvent.match_id == match.id,
                MatchTimelineEvent.event_type.in_(INCIDENT_TYPES),
            )
        )
        or 0
    )
    sla_alerts = int(
        await session.scalar(
            select(func.count(MatchSlaAlert.id)).where(MatchSlaAlert.match_id == match.id)
        )
        or 0
    )
    crew_members = int(
        await session.scalar(
            select(func.count(MatchCrewMember.id)).where(MatchCrewMember.match_id == match.id)
        )
        or 0
    )
    handoffs = int(
        await session.scalar(
            select(func.count(MatchCrewHandoff.id)).where(MatchCrewHandoff.match_id == match.id)
        )
        or 0
    )
    markers = int(
        await session.scalar(
            select(func.count(MatchReplayMarker.id)).where(
                MatchReplayMarker.match_id == match.id
            )
        )
        or 0
    )
    vod_assets = int(
        await session.scalar(
            select(func.count(MatchVodAsset.id)).where(MatchVodAsset.match_id == match.id)
        )
        or 0
    )
    metrics = ProductionReportMetrics(
        active_seconds=active_duration_seconds(clock),
        total_pause_seconds=clock.total_pause_seconds,
        incidents=incidents,
        sla_alerts=sla_alerts,
        failed_destinations=sum(
            item.status == BroadcastDestinationStatus.FAILED for item in destinations
        ),
        ready_clips=sum(item.status == ClipExportStatus.READY for item in clips),
        failed_clips=sum(item.status == ClipExportStatus.FAILED for item in clips),
    )
    data: dict[str, object] = {
        "active_seconds": metrics.active_seconds,
        "total_pause_seconds": metrics.total_pause_seconds,
        "incidents": metrics.incidents,
        "sla_alerts": metrics.sla_alerts,
        "crew_members": crew_members,
        "handoffs": handoffs,
        "replay_markers": markers,
        "vod_assets": vod_assets,
        "broadcast_destinations": len(destinations),
        "failed_destinations": metrics.failed_destinations,
        "ready_clips": metrics.ready_clips,
        "failed_clips": metrics.failed_clips,
    }
    return metrics, data


@router.post(
    "/matches/{match_id}/production-report",
    response_model=ProductionReportRead,
    status_code=201,
)
async def generate_production_report(
    match_id: UUID,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> MatchProductionReport:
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
    if match.status not in TERMINAL_MATCH_STATUSES and (
        live is None or live.state != MatchLiveState.ENDED
    ):
        raise HTTPException(409, "Production report is available after the live session ends")
    metrics, report_data = await _report_metrics(session, match)
    current_version = int(
        await session.scalar(
            select(func.max(MatchProductionReport.version)).where(
                MatchProductionReport.match_id == match_id
            )
        )
        or 0
    )
    report = MatchProductionReport(
        match_id=match_id,
        version=current_version + 1,
        grade=production_health_grade(metrics),
        summary=production_summary(metrics),
        report_data=report_data,
        generated_by_id=user_id,
    )
    session.add(report)
    add_audit_log(
        session,
        action="match.production_report.generated",
        actor_id=user_id,
        tournament_id=match.tournament_id,
        details={"match_id": match.id, "version": report.version, "grade": report.grade},
    )
    await session.commit()
    await session.refresh(report)
    await hub.publish(
        match.tournament_id,
        "match.production_report.generated",
        {"id": str(match.id), "report_id": str(report.id), "grade": report.grade},
    )
    return report


@router.get(
    "/matches/{match_id}/production-report",
    response_model=ProductionReportRead,
)
async def latest_production_report(
    match_id: UUID,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> MatchProductionReport:
    await _match_or_404(session, match_id)
    await _require_production_access(
        session,
        match_id,
        user_id,
        claims,
        writable=False,
    )
    report = await session.scalar(
        select(MatchProductionReport)
        .where(MatchProductionReport.match_id == match_id)
        .order_by(MatchProductionReport.version.desc())
        .limit(1)
    )
    if report is None:
        raise HTTPException(404, "Production report has not been generated")
    return report
