from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import UUID

from tournament_hub.domain.enums import ClipExportStatus, VodProvider

WEBHOOK_SIGNATURE_PREFIX = "sha256="
SUPPORTED_PROVIDER_EVENTS = {
    "broadcast.health",
    "clip.failed",
    "clip.processing",
    "clip.ready",
    "vod.synced",
}
SAFE_PROVIDER_FIELDS = {
    "clip_id",
    "clip_url",
    "destination_id",
    "duration_seconds",
    "error",
    "external_id",
    "health_score",
    "match_id",
    "provider_job_id",
    "status",
    "title",
    "type",
    "vod_url",
}


class WebhookSignatureError(ValueError):
    """Raised when a provider webhook signature cannot be trusted."""


@dataclass(frozen=True, slots=True)
class ProviderEventEnvelope:
    event_type: str
    match_id: UUID | None
    payload: dict[str, object]


@dataclass(frozen=True, slots=True)
class ClipDispatchRequest:
    clip_id: UUID
    provider: VodProvider
    vod_url: str
    external_id: str
    start_seconds: int
    end_seconds: int


@dataclass(frozen=True, slots=True)
class ClipDispatchResult:
    status: ClipExportStatus
    adapter_name: str
    provider_job_id: str = ""
    clip_url: str = ""


class ProviderAdapter(Protocol):
    provider: VodProvider
    name: str

    async def dispatch_clip(self, request: ClipDispatchRequest) -> ClipDispatchResult: ...


class ProviderAdapterRegistry:
    def __init__(self) -> None:
        self._adapters: dict[VodProvider, ProviderAdapter] = {}

    def register(self, adapter: ProviderAdapter) -> None:
        self._adapters[adapter.provider] = adapter

    def get(self, provider: VodProvider) -> ProviderAdapter:
        try:
            return self._adapters[provider]
        except KeyError as exc:
            raise LookupError(f"No clip adapter registered for {provider.value}") from exc

    def providers(self) -> tuple[VodProvider, ...]:
        return tuple(sorted(self._adapters, key=lambda item: item.value))


def sign_webhook(secret: str, body: bytes, timestamp: int | str) -> str:
    if not secret:
        raise ValueError("Webhook secret must not be empty")
    message = str(timestamp).encode() + b"." + body
    digest = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
    return f"{WEBHOOK_SIGNATURE_PREFIX}{digest}"


def verify_webhook_signature(
    secret: str,
    body: bytes,
    timestamp_header: str,
    signature_header: str,
    *,
    now: datetime | None = None,
    tolerance_seconds: int = 300,
) -> int:
    try:
        timestamp = int(timestamp_header)
    except (TypeError, ValueError) as exc:
        raise WebhookSignatureError("Invalid webhook timestamp") from exc
    moment = now or datetime.now(UTC)
    if abs(int(moment.timestamp()) - timestamp) > max(1, tolerance_seconds):
        raise WebhookSignatureError("Webhook timestamp is outside the replay window")
    normalized = signature_header.strip().lower()
    if not normalized.startswith(WEBHOOK_SIGNATURE_PREFIX):
        raise WebhookSignatureError("Webhook signature must use sha256")
    provided = normalized.removeprefix(WEBHOOK_SIGNATURE_PREFIX)
    if len(provided) != 64:
        raise WebhookSignatureError("Webhook signature has an invalid length")
    try:
        int(provided, 16)
    except ValueError as exc:
        raise WebhookSignatureError("Webhook signature is not hexadecimal") from exc
    expected = sign_webhook(secret, body, timestamp)
    if not hmac.compare_digest(expected, normalized):
        raise WebhookSignatureError("Webhook signature mismatch")
    return timestamp


def payload_sha256(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def parse_provider_event(payload: object) -> ProviderEventEnvelope:
    if not isinstance(payload, dict):
        raise ValueError("Webhook body must be a JSON object")
    raw_type = payload.get("type")
    if not isinstance(raw_type, str) or raw_type not in SUPPORTED_PROVIDER_EVENTS:
        raise ValueError("Unsupported provider event type")
    raw_match_id = payload.get("match_id")
    match_id: UUID | None = None
    if raw_match_id is not None:
        try:
            match_id = UUID(str(raw_match_id))
        except ValueError as exc:
            raise ValueError("match_id must be a UUID") from exc
    return ProviderEventEnvelope(
        event_type=raw_type,
        match_id=match_id,
        payload={str(key): value for key, value in payload.items()},
    )


def redact_provider_payload(payload: dict[str, object]) -> dict[str, object]:
    redacted: dict[str, object] = {}
    for key in SAFE_PROVIDER_FIELDS:
        value = payload.get(key)
        if isinstance(value, str | int | float | bool) or value is None:
            redacted[key] = value
    return redacted


def clip_retry_delay_seconds(
    attempts: int,
    *,
    base_seconds: int = 5,
    maximum_seconds: int = 300,
) -> int:
    exponent = max(0, attempts - 1)
    return min(maximum_seconds, max(1, base_seconds) * (2**exponent))


def append_clip_window(vod_url: str, start_seconds: int, end_seconds: int) -> str:
    if not vod_url.startswith(("https://", "http://")):
        raise ValueError("VOD URL must use http or https")
    if start_seconds < 0 or end_seconds <= start_seconds:
        raise ValueError("Invalid clip window")
    parts = urlsplit(vod_url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["start"] = str(start_seconds)
    query["end"] = str(end_seconds)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def deterministic_provider_job_id(provider: VodProvider, clip_id: UUID) -> str:
    digest = hashlib.sha256(f"{provider.value}:{clip_id}".encode()).hexdigest()[:24]
    return f"{provider.value}-{digest}"


def canonical_webhook_body(payload: dict[str, object]) -> bytes:
    return json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
