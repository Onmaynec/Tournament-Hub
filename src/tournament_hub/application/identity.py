from __future__ import annotations

import json
import secrets
from collections.abc import Awaitable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol
from uuid import UUID

from tournament_hub.domain.enums import IdentityPlatform
from tournament_hub.domain.exceptions import InvalidLinkCode

_LINK_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


@dataclass(frozen=True, slots=True)
class LinkCodePayload:
    user_id: UUID
    source_platform: IdentityPlatform
    target_platform: IdentityPlatform
    created_at: datetime


class LinkCodeStore(Protocol):
    def put(
        self,
        code: str,
        payload: LinkCodePayload,
        ttl_seconds: int,
    ) -> Awaitable[None]: ...

    def pop(self, code: str) -> Awaitable[LinkCodePayload | None]: ...


class MemoryLinkCodeStore:
    """Small async store used by tests and local development without Redis."""

    def __init__(self) -> None:
        self._items: dict[str, tuple[LinkCodePayload, datetime]] = {}

    async def put(self, code: str, payload: LinkCodePayload, ttl_seconds: int) -> None:
        self._items[code] = (payload, datetime.now(UTC) + timedelta(seconds=ttl_seconds))

    async def pop(self, code: str) -> LinkCodePayload | None:
        item = self._items.pop(code, None)
        if item is None:
            return None
        payload, expires_at = item
        if expires_at <= datetime.now(UTC):
            return None
        return payload


class RedisLinkCodeStore:
    """Redis-backed single-use link codes with an atomic GETDEL operation."""

    def __init__(self, redis: Any, *, prefix: str = "tournament-hub:link-code") -> None:
        self.redis = redis
        self.prefix = prefix

    def _key(self, code: str) -> str:
        return f"{self.prefix}:{code}"

    async def put(self, code: str, payload: LinkCodePayload, ttl_seconds: int) -> None:
        data = asdict(payload)
        data["user_id"] = str(payload.user_id)
        data["source_platform"] = payload.source_platform.value
        data["target_platform"] = payload.target_platform.value
        data["created_at"] = payload.created_at.isoformat()
        await self.redis.set(self._key(code), json.dumps(data), ex=ttl_seconds)

    async def pop(self, code: str) -> LinkCodePayload | None:
        raw = await self.redis.getdel(self._key(code))
        if raw is None:
            return None
        data = json.loads(raw)
        return LinkCodePayload(
            user_id=UUID(data["user_id"]),
            source_platform=IdentityPlatform(data["source_platform"]),
            target_platform=IdentityPlatform(data["target_platform"]),
            created_at=datetime.fromisoformat(data["created_at"]),
        )


class LinkCodeService:
    def __init__(self, store: LinkCodeStore, *, ttl_seconds: int = 600) -> None:
        if ttl_seconds < 30:
            raise ValueError("Link code TTL must be at least 30 seconds")
        self.store = store
        self.ttl_seconds = ttl_seconds

    async def issue(
        self,
        user_id: UUID,
        source_platform: IdentityPlatform,
        target_platform: IdentityPlatform,
    ) -> str:
        if source_platform == target_platform:
            raise ValueError("Source and target platforms must differ")
        code = "".join(secrets.choice(_LINK_ALPHABET) for _ in range(8))
        await self.store.put(
            code,
            LinkCodePayload(
                user_id=user_id,
                source_platform=source_platform,
                target_platform=target_platform,
                created_at=datetime.now(UTC),
            ),
            self.ttl_seconds,
        )
        return code

    async def consume(self, code: str, platform: IdentityPlatform) -> LinkCodePayload:
        normalized = code.strip().upper().replace("-", "")
        payload = await self.store.pop(normalized)
        if payload is None or payload.target_platform != platform:
            raise InvalidLinkCode("Link code is invalid, expired or intended for another platform")
        return payload
