from __future__ import annotations

import asyncio
import os
import socket
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from prometheus_client import Counter, Gauge
from redis.asyncio import Redis
from sqlalchemy import and_, or_, select

from tournament_hub.application.provider_gateway import (
    ClipDispatchRequest,
    clip_retry_delay_seconds,
)
from tournament_hub.domain.enums import ClipExportStatus
from tournament_hub.infrastructure.config import get_settings
from tournament_hub.infrastructure.database import SessionFactory
from tournament_hub.infrastructure.provider_adapters import build_provider_adapter_registry
from tournament_hub.infrastructure.reliability_models import MatchClipExport, MatchVodAsset

settings = get_settings()
registry = build_provider_adapter_registry(settings.provider_adapter_modules)
worker_id = f"{socket.gethostname()}:{os.getpid()}:{uuid4().hex[:8]}"
processed_total = Counter(
    "tournament_hub_clip_worker_processed_total",
    "Clip jobs completed by status",
    ["status", "provider"],
)
failures_total = Counter(
    "tournament_hub_clip_worker_failures_total",
    "Clip worker dispatch failures",
    ["provider"],
)
queue_depth = Gauge("tournament_hub_clip_worker_queue_depth", "Queued clip jobs")
last_heartbeat = Gauge(
    "tournament_hub_clip_worker_last_heartbeat_timestamp",
    "Last clip worker heartbeat",
)


async def _claim_clip() -> UUID | None:
    now = datetime.now(UTC)
    stale_before = now - timedelta(seconds=max(5, settings.clip_worker_lease_seconds))
    async with SessionFactory() as session:
        clip = await session.scalar(
            select(MatchClipExport)
            .where(
                or_(
                    and_(
                        MatchClipExport.status == ClipExportStatus.QUEUED,
                        or_(
                            MatchClipExport.next_attempt_at.is_(None),
                            MatchClipExport.next_attempt_at <= now,
                        ),
                    ),
                    and_(
                        MatchClipExport.status == ClipExportStatus.PROCESSING,
                        MatchClipExport.provider_job_id == "",
                        or_(
                            MatchClipExport.leased_at.is_(None),
                            MatchClipExport.leased_at <= stale_before,
                        ),
                    ),
                )
            )
            .order_by(MatchClipExport.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if clip is None:
            return None
        clip.status = ClipExportStatus.PROCESSING
        clip.attempts += 1
        clip.leased_at = now
        clip.lease_owner = worker_id
        clip.next_attempt_at = None
        clip.error = ""
        await session.commit()
        return clip.id


async def _dispatch_clip(clip_id: UUID) -> None:
    async with SessionFactory() as session:
        clip = await session.get(MatchClipExport, clip_id)
        if clip is None or clip.status != ClipExportStatus.PROCESSING:
            return
        if clip.lease_owner != worker_id:
            return
        asset = await session.get(MatchVodAsset, clip.vod_asset_id)
        if asset is None:
            await _retry_or_fail(session, clip, "VOD asset no longer exists", provider="unknown")
            return
        request = ClipDispatchRequest(
            clip_id=clip.id,
            provider=asset.provider,
            vod_url=asset.vod_url,
            external_id=asset.external_id,
            start_seconds=clip.start_seconds,
            end_seconds=clip.end_seconds,
        )
        provider_name = asset.provider.value

    try:
        adapter = registry.get(request.provider)
        result = await adapter.dispatch_clip(request)
    except Exception as exc:
        async with SessionFactory() as session:
            clip = await session.get(MatchClipExport, clip_id)
            if clip is not None and clip.status == ClipExportStatus.PROCESSING:
                await _retry_or_fail(session, clip, str(exc), provider=provider_name)
        return

    async with SessionFactory() as session:
        clip = await session.get(MatchClipExport, clip_id)
        if clip is None or clip.status != ClipExportStatus.PROCESSING:
            return
        clip.adapter_name = result.adapter_name
        clip.provider_job_id = result.provider_job_id
        clip.clip_url = result.clip_url
        clip.error = ""
        clip.leased_at = None
        clip.lease_owner = ""
        if result.status == ClipExportStatus.READY:
            clip.status = ClipExportStatus.READY
            clip.completed_at = datetime.now(UTC)
        elif result.status == ClipExportStatus.PROCESSING:
            clip.status = ClipExportStatus.PROCESSING
            clip.completed_at = None
        else:
            clip.status = ClipExportStatus.FAILED
            clip.completed_at = datetime.now(UTC)
            clip.error = "Adapter returned an unsupported terminal status"
        await session.commit()
        processed_total.labels(clip.status.value, provider_name).inc()


async def _retry_or_fail(
    session,  # type: ignore[no-untyped-def]
    clip: MatchClipExport,
    error: str,
    *,
    provider: str,
) -> None:
    now = datetime.now(UTC)
    clip.error = error[:2000]
    clip.last_error_at = now
    clip.leased_at = None
    clip.lease_owner = ""
    clip.provider_job_id = ""
    failures_total.labels(provider).inc()
    if clip.attempts >= max(1, settings.clip_worker_max_attempts):
        clip.status = ClipExportStatus.FAILED
        clip.completed_at = now
    else:
        delay = clip_retry_delay_seconds(
            clip.attempts,
            base_seconds=settings.clip_worker_retry_base_seconds,
        )
        clip.status = ClipExportStatus.QUEUED
        clip.next_attempt_at = now + timedelta(seconds=delay)
        clip.completed_at = None
    await session.commit()


async def _queued_count() -> int:
    async with SessionFactory() as session:
        rows = await session.scalars(
            select(MatchClipExport.id).where(MatchClipExport.status == ClipExportStatus.QUEUED)
        )
        return len(list(rows))


async def run_clip_worker() -> None:
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    poll_seconds = max(1, settings.clip_worker_poll_seconds)
    try:
        while True:
            heartbeat = datetime.now(UTC)
            await redis.set(
                f"tournament-hub:clip-worker:{worker_id}:heartbeat",
                heartbeat.isoformat(),
                ex=max(30, settings.clip_worker_lease_seconds * 2),
            )
            last_heartbeat.set(heartbeat.timestamp())
            queue_depth.set(await _queued_count())
            clip_id = await _claim_clip()
            if clip_id is None:
                await asyncio.sleep(poll_seconds)
                continue
            await _dispatch_clip(clip_id)
    finally:
        await redis.aclose()


if __name__ == "__main__":
    asyncio.run(run_clip_worker())
