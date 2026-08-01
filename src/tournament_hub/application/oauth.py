from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from typing import Protocol

from tournament_hub.domain.exceptions import InvalidLinkCode


@dataclass(frozen=True, slots=True)
class OAuthState:
    redirect_uri: str
    nonce: str


class OAuthStateStore(Protocol):
    async def put(self, state: str, payload: OAuthState, ttl_seconds: int) -> None: ...

    async def pop(self, state: str) -> OAuthState | None: ...


class MemoryOAuthStateStore:
    def __init__(self) -> None:
        self.values: dict[str, OAuthState] = {}

    async def put(self, state: str, payload: OAuthState, ttl_seconds: int) -> None:
        del ttl_seconds
        self.values[state] = payload

    async def pop(self, state: str) -> OAuthState | None:
        return self.values.pop(state, None)


class RedisOAuthStateStore:
    def __init__(self, redis: object, *, prefix: str = "tournament-hub:oauth:") -> None:
        self.redis = redis
        self.prefix = prefix

    async def put(self, state: str, payload: OAuthState, ttl_seconds: int) -> None:
        value = f"{payload.redirect_uri}\n{payload.nonce}"
        await self.redis.set(  # type: ignore[attr-defined]
            f"{self.prefix}{state}",
            value,
            ex=ttl_seconds,
        )

    async def pop(self, state: str) -> OAuthState | None:
        value = await self.redis.getdel(f"{self.prefix}{state}")  # type: ignore[attr-defined]
        if not value:
            return None
        redirect_uri, nonce = str(value).split("\n", 1)
        return OAuthState(redirect_uri=redirect_uri, nonce=nonce)


class OAuthStateService:
    def __init__(
        self,
        store: OAuthStateStore,
        *,
        allowed_redirects: set[str],
        ttl_seconds: int = 600,
    ) -> None:
        self.store = store
        self.allowed_redirects = allowed_redirects
        self.ttl_seconds = ttl_seconds

    async def issue(self, redirect_uri: str) -> str:
        if redirect_uri not in self.allowed_redirects:
            raise ValueError("Redirect URI is not allowed")
        state = secrets.token_urlsafe(32)
        await self.store.put(
            state,
            OAuthState(redirect_uri=redirect_uri, nonce=secrets.token_urlsafe(16)),
            self.ttl_seconds,
        )
        return state

    async def consume(self, state: str) -> OAuthState:
        payload = await self.store.pop(state)
        if payload is None:
            raise InvalidLinkCode("OAuth state is invalid, expired or already used")
        return payload


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)
