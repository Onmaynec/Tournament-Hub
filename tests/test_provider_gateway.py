from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from tournament_hub.application.provider_gateway import (
    ClipDispatchRequest,
    WebhookSignatureError,
    append_clip_window,
    canonical_webhook_body,
    clip_retry_delay_seconds,
    parse_provider_event,
    redact_provider_payload,
    sign_webhook,
    verify_webhook_signature,
)
from tournament_hub.domain.enums import ClipExportStatus, VodProvider
from tournament_hub.infrastructure.provider_adapters import build_provider_adapter_registry


def test_webhook_signature_round_trip() -> None:
    now = datetime(2026, 8, 2, 10, 0, tzinfo=UTC)
    body = canonical_webhook_body({"type": "clip.ready", "clip_id": str(UUID(int=1))})
    timestamp = int(now.timestamp())
    signature = sign_webhook("secret", body, timestamp)
    assert (
        verify_webhook_signature(
            "secret",
            body,
            str(timestamp),
            signature,
            now=now,
        )
        == timestamp
    )


def test_webhook_signature_rejects_tampering() -> None:
    now = datetime(2026, 8, 2, 10, 0, tzinfo=UTC)
    body = b'{"type":"clip.ready"}'
    signature = sign_webhook("secret", body, int(now.timestamp()))
    with pytest.raises(WebhookSignatureError, match="mismatch"):
        verify_webhook_signature(
            "secret",
            body + b" ",
            str(int(now.timestamp())),
            signature,
            now=now,
        )


def test_webhook_signature_rejects_replay() -> None:
    now = datetime(2026, 8, 2, 10, 0, tzinfo=UTC)
    timestamp = int((now - timedelta(minutes=6)).timestamp())
    body = b"{}"
    signature = sign_webhook("secret", body, timestamp)
    with pytest.raises(WebhookSignatureError, match="replay window"):
        verify_webhook_signature(
            "secret",
            body,
            str(timestamp),
            signature,
            now=now,
            tolerance_seconds=300,
        )


def test_provider_event_parser_validates_type_and_match() -> None:
    match_id = UUID(int=2)
    event = parse_provider_event({"type": "vod.synced", "match_id": str(match_id)})
    assert event.event_type == "vod.synced"
    assert event.match_id == match_id
    with pytest.raises(ValueError, match="Unsupported"):
        parse_provider_event({"type": "unknown"})


def test_provider_payload_redaction_drops_secrets() -> None:
    redacted = redact_provider_payload(
        {
            "type": "clip.ready",
            "clip_id": "clip",
            "clip_url": "https://example.test/clip",
            "access_token": "do-not-store",
            "nested": {"secret": "do-not-store"},
        }
    )
    assert redacted["clip_id"] == "clip"
    assert "access_token" not in redacted
    assert "nested" not in redacted


def test_clip_retry_delay_is_exponential_and_capped() -> None:
    assert clip_retry_delay_seconds(1) == 5
    assert clip_retry_delay_seconds(2) == 10
    assert clip_retry_delay_seconds(20) == 300


def test_clip_window_url_preserves_existing_query() -> None:
    url = append_clip_window("https://video.test/watch?id=7", 12, 40)
    assert "id=7" in url
    assert "start=12" in url
    assert "end=40" in url


@pytest.mark.asyncio
async def test_custom_adapter_completes_immediately() -> None:
    registry = build_provider_adapter_registry()
    result = await registry.get(VodProvider.CUSTOM).dispatch_clip(
        ClipDispatchRequest(
            clip_id=UUID(int=3),
            provider=VodProvider.CUSTOM,
            vod_url="https://video.test/vod",
            external_id="vod-3",
            start_seconds=10,
            end_seconds=20,
        )
    )
    assert result.status == ClipExportStatus.READY
    assert result.clip_url.endswith("start=10&end=20")


@pytest.mark.asyncio
async def test_remote_adapter_waits_for_signed_webhook() -> None:
    registry = build_provider_adapter_registry()
    result = await registry.get(VodProvider.TWITCH).dispatch_clip(
        ClipDispatchRequest(
            clip_id=UUID(int=4),
            provider=VodProvider.TWITCH,
            vod_url="https://twitch.test/vod/4",
            external_id="4",
            start_seconds=10,
            end_seconds=20,
        )
    )
    assert result.status == ClipExportStatus.PROCESSING
    assert result.provider_job_id.startswith("twitch-")


def test_payload_hash_changes_when_body_changes() -> None:
    from tournament_hub.application.provider_gateway import payload_sha256

    assert payload_sha256(b"one") != payload_sha256(b"two")
