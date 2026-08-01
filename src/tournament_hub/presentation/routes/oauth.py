from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from uuid import UUID

import httpx
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.audit import add_audit_log
from tournament_hub.application.oauth import (
    MemoryOAuthStateStore,
    OAuthStateService,
    OAuthStateStore,
    RedisOAuthStateStore,
    hash_refresh_token,
    new_refresh_token,
)
from tournament_hub.domain.enums import IdentityPlatform, UserRole
from tournament_hub.domain.exceptions import InvalidLinkCode
from tournament_hub.infrastructure.config import get_settings
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.models import RefreshSession, User, UserIdentity
from tournament_hub.infrastructure.security import create_access_token
from tournament_hub.presentation.dependencies import current_user_id
from tournament_hub.presentation.schemas import AuthSessionRead, UserIdentityRead, UserRead

router = APIRouter(prefix="/api/v1/auth")
settings = get_settings()
oauth_store: OAuthStateStore
try:
    oauth_store = RedisOAuthStateStore(Redis.from_url(settings.redis_url, decode_responses=True))
except Exception:  # pragma: no cover - developer fallback
    oauth_store = MemoryOAuthStateStore()
oauth_states = OAuthStateService(
    oauth_store,
    allowed_redirects=settings.oauth_allowed_redirect_set,
    ttl_seconds=settings.oauth_state_ttl_seconds,
)


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    response.set_cookie(
        "th_access",
        access_token,
        max_age=settings.jwt_access_minutes * 60,
        path="/",
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
        domain=settings.auth_cookie_domain,
    )
    response.set_cookie(
        "th_refresh",
        refresh_token,
        max_age=settings.jwt_refresh_days * 86400,
        path="/api/v1/auth",
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
        domain=settings.auth_cookie_domain,
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie("th_access", path="/", domain=settings.auth_cookie_domain)
    response.delete_cookie(
        "th_refresh",
        path="/api/v1/auth",
        domain=settings.auth_cookie_domain,
    )


async def _create_refresh_session(
    session: AsyncSession,
    user: User,
    request: Request,
) -> str:
    token = new_refresh_token()
    session.add(
        RefreshSession(
            user_id=user.id,
            token_hash=hash_refresh_token(token),
            expires_at=datetime.now(UTC) + timedelta(days=settings.jwt_refresh_days),
            user_agent=request.headers.get("user-agent", "")[:255] or None,
            ip_address=request.client.host if request.client else None,
        )
    )
    return token


@router.get("/discord/login")
async def discord_login(redirect_uri: str) -> RedirectResponse:
    if not settings.discord_client_id:
        raise HTTPException(503, "Discord OAuth2 is not configured")
    redirect_uri = redirect_uri.rstrip("/")
    try:
        state = await oauth_states.issue(redirect_uri)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    query = urlencode(
        {
            "client_id": settings.discord_client_id,
            "redirect_uri": settings.discord_redirect_uri,
            "response_type": "code",
            "scope": settings.discord_oauth_scopes,
            "state": state,
            "prompt": "none",
        }
    )
    return RedirectResponse(f"https://discord.com/oauth2/authorize?{query}")


@router.get("/discord/callback")
async def discord_callback(
    code: str,
    state: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> RedirectResponse:
    if not settings.discord_client_id or not settings.discord_client_secret:
        raise HTTPException(503, "Discord OAuth2 is not configured")
    try:
        oauth_state = await oauth_states.consume(state)
    except InvalidLinkCode as exc:
        raise HTTPException(status.HTTP_410_GONE, str(exc)) from exc

    async with httpx.AsyncClient(timeout=15) as client:
        token_response = await client.post(
            "https://discord.com/api/v10/oauth2/token",
            data={
                "client_id": settings.discord_client_id,
                "client_secret": settings.discord_client_secret,
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": settings.discord_redirect_uri,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if token_response.status_code >= 400:
            raise HTTPException(401, "Discord authorization code was rejected")
        discord_token = token_response.json().get("access_token")
        if not isinstance(discord_token, str):
            raise HTTPException(401, "Discord access token is missing")
        profile_response = await client.get(
            "https://discord.com/api/v10/users/@me",
            headers={"Authorization": f"Bearer {discord_token}"},
        )
        profile_response.raise_for_status()
        profile = profile_response.json()

    external_id = str(profile["id"])
    identity = await session.scalar(
        select(UserIdentity).where(
            UserIdentity.platform == IdentityPlatform.DISCORD,
            UserIdentity.external_id == external_id,
        )
    )
    if identity is None:
        display_name = profile.get("global_name") or profile.get("username") or "Discord player"
        user = User(display_name=str(display_name)[:80], role=UserRole.PLAYER)
        session.add(user)
        await session.flush()
        identity = UserIdentity(
            user_id=user.id,
            platform=IdentityPlatform.DISCORD,
            external_id=external_id,
            username=str(profile.get("username") or "")[:128] or None,
        )
        session.add(identity)
        add_audit_log(
            session,
            action="oauth.discord.user_created",
            actor_id=user.id,
            details={"discord_id": external_id},
        )
    else:
        linked_user = await session.get(User, identity.user_id)
        if linked_user is None:
            raise HTTPException(409, "Linked Tournament Hub user is missing")
        user = linked_user
        identity.username = str(profile.get("username") or "")[:128] or None

    refresh_token = await _create_refresh_session(session, user, request)
    access_token = create_access_token(user.id, user.role.value)
    add_audit_log(
        session,
        action="oauth.discord.login",
        actor_id=user.id,
        details={"discord_id": external_id},
    )
    await session.commit()
    response = RedirectResponse(oauth_state.redirect_uri)
    _set_auth_cookies(response, access_token, refresh_token)
    return response


@router.post("/refresh")
async def refresh_session(
    request: Request,
    th_refresh: str | None = Cookie(default=None),
    session: AsyncSession = Depends(get_session),
) -> Response:
    if not th_refresh:
        raise HTTPException(401, "Refresh token is missing")
    record = await session.scalar(
        select(RefreshSession).where(RefreshSession.token_hash == hash_refresh_token(th_refresh))
    )
    now = datetime.now(UTC)
    if record is None or record.revoked_at is not None or record.expires_at <= now:
        raise HTTPException(401, "Refresh token is invalid or expired")
    user = await session.get(User, record.user_id)
    if user is None:
        raise HTTPException(401, "User is missing")
    record.revoked_at = now
    replacement = await _create_refresh_session(session, user, request)
    await session.commit()
    response = Response(status_code=204)
    _set_auth_cookies(response, create_access_token(user.id, user.role.value), replacement)
    return response


@router.post("/logout")
async def logout(
    th_refresh: str | None = Cookie(default=None),
    session: AsyncSession = Depends(get_session),
) -> Response:
    if th_refresh:
        record = await session.scalar(
            select(RefreshSession).where(
                RefreshSession.token_hash == hash_refresh_token(th_refresh)
            )
        )
        if record is not None:
            record.revoked_at = datetime.now(UTC)
            await session.commit()
    response = Response(status_code=204)
    _clear_auth_cookies(response)
    return response


@router.get("/session", response_model=AuthSessionRead)
async def auth_session(
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> AuthSessionRead:
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    identities = list(
        await session.scalars(
            select(UserIdentity)
            .where(UserIdentity.user_id == user_id)
            .order_by(UserIdentity.created_at)
        )
    )
    return AuthSessionRead(
        user=UserRead.model_validate(user),
        identities=[UserIdentityRead.model_validate(item) for item in identities],
    )
