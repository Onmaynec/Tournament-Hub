from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.audit import add_audit_log
from tournament_hub.application.provider_gateway import (
    ProviderEventEnvelope,
    WebhookSignatureError,
    parse_provider_event,
    payload_sha256,
    redact_provider_payload,
    verify_webhook_signature,
)
from tournament_hub.application.reliability import DestinationCandidate, choose_failover_destination
from tournament_hub.application.report_exports import (
    ProductionReportDocument,
    render_production_report_csv,
    render_production_report_pdf,
)
from tournament_hub.domain.enums import (
    BroadcastDestinationStatus,
    BroadcastStatus,
    ClipExportStatus,
    ProviderWebhookStatus,
    VodProvider,
    VodSyncStatus,
)
from tournament_hub.infrastructure.config import get_settings
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.live_models import MatchBroadcast
from tournament_hub.infrastructure.models import Match
from tournament_hub.infrastructure.provider_adapters import build_provider_adapter_registry
from tournament_hub.infrastructure.provider_models import ProviderWebhookEvent
from tournament_hub.infrastructure.reliability_models import (
    MatchBroadcastDestination,
    MatchClipExport,
    MatchProductionReport,
    MatchVodAsset,
)
from tournament_hub.presentation.dependencies import (
    current_claims,
    current_user_id,
    organizer_claims,
)
from tournament_hub.presentation.provider_schemas import (
    ProviderAdapterStatusRead,
    ProviderWebhookReceiptRead,
)
from tournament_hub.presentation.realtime import hub
from tournament_hub.presentation.routes.live_matches import _match_or_404
from tournament_hub.presentation.routes.production import _require_production_access

router = APIRouter(prefix="/api/v1")
settings = get_settings()
adapter_registry = build_provider_adapter_registry(settings.provider_adapter_modules)


def _required_uuid(payload: dict[str, object], key: str) -> UUID:
    value = payload.get(key)
    try:
        return UUID(str(value))
    except (TypeError, ValueError) as exc:
        raise HTTPException(422, f"{key} must be a UUID") from exc


def _required_string(payload: dict[str, object], key: str, *, maximum: int = 500) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise HTTPException(422, f"{key} must be a non-empty string")
    return value.strip()[:maximum]


def _required_integer(
    payload: dict[str, object],
    key: str,
    *,
    minimum: int,
    maximum: int,
) -> int:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, str | int | float):
        raise HTTPException(422, f"{key} must be an integer")
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise HTTPException(422, f"{key} must be an integer") from exc
    if not minimum <= parsed <= maximum:
        raise HTTPException(422, f"{key} must be between {minimum} and {maximum}")
    return parsed


def _http_url(payload: dict[str, object], key: str) -> str:
    value = _required_string(payload, key)
    if not value.startswith(("https://", "http://")):
        raise HTTPException(422, f"{key} must use http or https")
    return value


async def _apply_clip_event(
    session: AsyncSession,
    provider: VodProvider,
    envelope: ProviderEventEnvelope,
) -> tuple[Match, str]:
    clip_id = _required_uuid(envelope.payload, "clip_id")
    clip = await session.get(MatchClipExport, clip_id)
    if clip is None:
        raise HTTPException(404, "Clip export not found")
    asset = await session.get(MatchVodAsset, clip.vod_asset_id)
    if asset is None or asset.provider != provider:
        raise HTTPException(409, "Clip export belongs to another provider")
    match = await _match_or_404(session, clip.match_id)
    if envelope.match_id is not None and envelope.match_id != match.id:
        raise HTTPException(409, "Webhook match_id does not match the clip")
    clip.provider_job_id = str(envelope.payload.get("provider_job_id") or "")[:180]
    clip.leased_at = None
    clip.lease_owner = ""
    if envelope.event_type == "clip.processing":
        clip.status = ClipExportStatus.PROCESSING
        clip.completed_at = None
        clip.error = ""
    elif envelope.event_type == "clip.ready":
        clip.status = ClipExportStatus.READY
        clip.clip_url = _http_url(envelope.payload, "clip_url")
        clip.completed_at = datetime.now(UTC)
        clip.error = ""
    else:
        clip.status = ClipExportStatus.FAILED
        clip.error = _required_string(envelope.payload, "error", maximum=2000)
        clip.last_error_at = datetime.now(UTC)
        clip.completed_at = datetime.now(UTC)
    return match, str(clip.id)


async def _apply_vod_event(
    session: AsyncSession,
    provider: VodProvider,
    envelope: ProviderEventEnvelope,
) -> tuple[Match, str]:
    if envelope.match_id is None:
        raise HTTPException(422, "match_id is required for vod.synced")
    match = await _match_or_404(session, envelope.match_id)
    external_id = _required_string(envelope.payload, "external_id", maximum=180)
    asset = await session.scalar(
        select(MatchVodAsset).where(
            MatchVodAsset.match_id == match.id,
            MatchVodAsset.provider == provider,
            MatchVodAsset.external_id == external_id,
        )
    )
    if asset is None:
        asset = MatchVodAsset(
            match_id=match.id,
            provider=provider,
            external_id=external_id,
            vod_url=_http_url(envelope.payload, "vod_url"),
        )
        session.add(asset)
        await session.flush()
    asset.vod_url = _http_url(envelope.payload, "vod_url")
    asset.title = str(envelope.payload.get("title") or "")[:240]
    asset.duration_seconds = _required_integer(
        envelope.payload,
        "duration_seconds",
        minimum=1,
        maximum=604800,
    )
    asset.sync_status = VodSyncStatus.SYNCED
    asset.synced_at = datetime.now(UTC)
    asset.sync_error = ""
    return match, str(asset.id)


async def _apply_broadcast_health(
    session: AsyncSession,
    provider: VodProvider,
    envelope: ProviderEventEnvelope,
) -> tuple[Match, str]:
    destination_id = _required_uuid(envelope.payload, "destination_id")
    destination = await session.get(MatchBroadcastDestination, destination_id)
    if destination is None:
        raise HTTPException(404, "Broadcast destination not found")
    if destination.platform.value != provider.value:
        raise HTTPException(409, "Destination belongs to another provider")
    match = await _match_or_404(session, destination.match_id)
    if envelope.match_id is not None and envelope.match_id != match.id:
        raise HTTPException(409, "Webhook match_id does not match the destination")
    raw_status = _required_string(envelope.payload, "status", maximum=32)
    try:
        destination.status = BroadcastDestinationStatus(raw_status)
    except ValueError as exc:
        raise HTTPException(422, "Unsupported broadcast destination status") from exc
    destination.health_score = _required_integer(
        envelope.payload,
        "health_score",
        minimum=0,
        maximum=100,
    )
    destination.last_health_at = datetime.now(UTC)
    if destination.status == BroadcastDestinationStatus.FAILED:
        destination.last_failure_at = datetime.now(UTC)
        destination.failure_count += 1
    if destination.is_primary and (
        destination.status == BroadcastDestinationStatus.FAILED or destination.health_score == 0
    ):
        rows = list(
            await session.scalars(
                select(MatchBroadcastDestination).where(
                    MatchBroadcastDestination.match_id == match.id
                )
            )
        )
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
            selected = await session.get(MatchBroadcastDestination, candidate.id)
            if selected is not None:
                for item in rows:
                    item.is_primary = item.id == selected.id
                    if item.id != selected.id and item.status == BroadcastDestinationStatus.LIVE:
                        item.status = BroadcastDestinationStatus.STANDBY
                selected.status = BroadcastDestinationStatus.LIVE
                selected.is_primary = True
                legacy = await session.scalar(
                    select(MatchBroadcast).where(MatchBroadcast.match_id == match.id)
                )
                if legacy is None:
                    legacy = MatchBroadcast(match_id=match.id, stream_url=selected.stream_url)
                    session.add(legacy)
                legacy.platform = selected.platform
                legacy.stream_url = selected.stream_url
                legacy.status = BroadcastStatus.LIVE
                legacy.started_at = legacy.started_at or datetime.now(UTC)
                legacy.ended_at = None
    return match, str(destination.id)


async def _apply_event(
    session: AsyncSession,
    provider: VodProvider,
    envelope: ProviderEventEnvelope,
) -> tuple[Match, str]:
    if envelope.event_type.startswith("clip."):
        return await _apply_clip_event(session, provider, envelope)
    if envelope.event_type == "vod.synced":
        return await _apply_vod_event(session, provider, envelope)
    return await _apply_broadcast_health(session, provider, envelope)


def _receipt(event: ProviderWebhookEvent, *, duplicate: bool) -> ProviderWebhookReceiptRead:
    return ProviderWebhookReceiptRead.model_validate(event).model_copy(
        update={"duplicate": duplicate}
    )


@router.post(
    "/provider-webhooks/{provider}",
    response_model=ProviderWebhookReceiptRead,
)
async def provider_webhook(
    provider: VodProvider,
    request: Request,
    event_id: str = Header(alias="X-Tournament-Hub-Event-Id"),
    timestamp_header: str = Header(alias="X-Tournament-Hub-Timestamp"),
    signature_header: str = Header(alias="X-Tournament-Hub-Signature"),
    session: AsyncSession = Depends(get_session),
) -> ProviderWebhookReceiptRead:
    if not event_id.strip() or len(event_id) > 180:
        raise HTTPException(422, "Invalid provider event id")
    secret = settings.provider_webhook_secret(provider)
    if not secret:
        raise HTTPException(503, f"Webhook secret for {provider.value} is not configured")
    body = await request.body()
    try:
        timestamp = verify_webhook_signature(
            secret,
            body,
            timestamp_header,
            signature_header,
            tolerance_seconds=settings.provider_webhook_tolerance_seconds,
        )
    except WebhookSignatureError as exc:
        raise HTTPException(401, str(exc)) from exc
    try:
        envelope = parse_provider_event(json.loads(body))
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc

    body_hash = payload_sha256(body)
    event = await session.scalar(
        select(ProviderWebhookEvent).where(
            ProviderWebhookEvent.provider == provider,
            ProviderWebhookEvent.event_id == event_id,
        )
    )
    if event is not None and event.payload_sha256 != body_hash:
        raise HTTPException(409, "Provider event ID was reused with a different payload")
    if event is not None and event.status != ProviderWebhookStatus.FAILED:
        return _receipt(event, duplicate=True)
    if event is None:
        event = ProviderWebhookEvent(
            provider=provider,
            event_id=event_id,
            event_type=envelope.event_type,
            signature_timestamp=datetime.fromtimestamp(timestamp, tz=UTC),
            payload_sha256=body_hash,
            match_id=envelope.match_id,
            event_data=redact_provider_payload(envelope.payload),
        )
        session.add(event)
        try:
            await session.flush()
        except IntegrityError:
            await session.rollback()
            duplicate = await session.scalar(
                select(ProviderWebhookEvent).where(
                    ProviderWebhookEvent.provider == provider,
                    ProviderWebhookEvent.event_id == event_id,
                )
            )
            if duplicate is None:
                raise
            return _receipt(duplicate, duplicate=True)
    else:
        event.status = ProviderWebhookStatus.RECEIVED
        event.error = ""
        event.processed_at = None
        event.payload_sha256 = body_hash
        event.event_type = envelope.event_type
        event.event_data = redact_provider_payload(envelope.payload)
        event.signature_timestamp = datetime.fromtimestamp(timestamp, tz=UTC)
        event.match_id = envelope.match_id

    try:
        async with session.begin_nested():
            match, object_id = await _apply_event(session, provider, envelope)
    except HTTPException as exc:
        event.status = ProviderWebhookStatus.FAILED
        event.error = str(exc.detail)[:2000]
        await session.commit()
        raise
    event.status = ProviderWebhookStatus.PROCESSED
    event.match_id = match.id
    event.object_id = object_id
    event.processed_at = datetime.now(UTC)
    add_audit_log(
        session,
        action="provider.webhook.processed",
        actor_id=None,
        tournament_id=match.tournament_id,
        details={
            "provider": provider,
            "event_id": event_id,
            "event_type": envelope.event_type,
            "match_id": match.id,
            "object_id": object_id,
        },
    )
    await session.commit()
    await session.refresh(event)
    await hub.publish(
        match.tournament_id,
        "provider.webhook.processed",
        {
            "id": str(match.id),
            "provider": provider.value,
            "event_type": envelope.event_type,
            "object_id": object_id,
        },
    )
    return _receipt(event, duplicate=False)


@router.get(
    "/matches/{match_id}/provider-events",
    response_model=list[ProviderWebhookReceiptRead],
)
async def provider_events(
    match_id: UUID,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[ProviderWebhookReceiptRead]:
    await _match_or_404(session, match_id)
    await _require_production_access(
        session,
        match_id,
        user_id,
        claims,
        writable=False,
    )
    events = list(
        await session.scalars(
            select(ProviderWebhookEvent)
            .where(ProviderWebhookEvent.match_id == match_id)
            .order_by(ProviderWebhookEvent.received_at.desc())
            .limit(100)
        )
    )
    return [_receipt(event, duplicate=False) for event in events]


@router.get("/provider-adapters", response_model=list[ProviderAdapterStatusRead])
async def provider_adapters(
    _: dict[str, object] = Depends(organizer_claims),
) -> list[ProviderAdapterStatusRead]:
    return [
        ProviderAdapterStatusRead(
            provider=provider,
            adapter_name=adapter_registry.get(provider).name,
            webhook_configured=bool(settings.provider_webhook_secret(provider)),
            clip_completion=("immediate" if provider == VodProvider.CUSTOM else "signed_webhook"),
        )
        for provider in adapter_registry.providers()
    ]


async def _report_or_404(
    session: AsyncSession,
    match_id: UUID,
) -> MatchProductionReport:
    report = await session.scalar(
        select(MatchProductionReport)
        .where(MatchProductionReport.match_id == match_id)
        .order_by(MatchProductionReport.version.desc())
        .limit(1)
    )
    if report is None:
        raise HTTPException(404, "Production report has not been generated")
    return report


def _report_document(report: MatchProductionReport) -> ProductionReportDocument:
    return ProductionReportDocument(
        report_id=report.id,
        match_id=report.match_id,
        version=report.version,
        grade=report.grade,
        summary=report.summary,
        generated_at=report.generated_at,
        metrics=dict(report.report_data),
    )


@router.get("/matches/{match_id}/production-report.csv")
async def production_report_csv(
    match_id: UUID,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> Response:
    await _match_or_404(session, match_id)
    await _require_production_access(session, match_id, user_id, claims, writable=False)
    report = await _report_or_404(session, match_id)
    return Response(
        content=render_production_report_csv(_report_document(report)),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="production-report-{match_id}-v{report.version}.csv"'
            )
        },
    )


@router.get("/matches/{match_id}/production-report.pdf")
async def production_report_pdf(
    match_id: UUID,
    claims: dict[str, object] = Depends(current_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> Response:
    await _match_or_404(session, match_id)
    await _require_production_access(session, match_id, user_id, claims, writable=False)
    report = await _report_or_404(session, match_id)
    return Response(
        content=render_production_report_pdf(_report_document(report)),
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="production-report-{match_id}-v{report.version}.pdf"'
            )
        },
    )
