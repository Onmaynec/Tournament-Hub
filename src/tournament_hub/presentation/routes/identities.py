from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.audit import add_audit_log
from tournament_hub.application.identity import (
    LinkCodeService,
    MemoryLinkCodeStore,
    RedisLinkCodeStore,
)
from tournament_hub.domain.enums import IdentityPlatform, UserRole
from tournament_hub.domain.exceptions import InvalidLinkCode
from tournament_hub.infrastructure.config import get_settings
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.models import User, UserIdentity
from tournament_hub.presentation.dependencies import bot_service_auth, current_user_id
from tournament_hub.presentation.schemas import (
    IntegrationIdentity,
    IntegrationLinkCodeIssue,
    IntegrationUnlink,
    LinkCodeConfirm,
    LinkCodeConfirmed,
    LinkCodeIssue,
    LinkCodeResponse,
    UserIdentityRead,
    UserRead,
)

router = APIRouter(prefix="/api/v1")
settings = get_settings()
link_store: MemoryLinkCodeStore | RedisLinkCodeStore
try:
    from redis.asyncio import Redis
except ImportError:  # pragma: no cover - developer fallback
    link_store = MemoryLinkCodeStore()
else:
    link_store = RedisLinkCodeStore(Redis.from_url(settings.redis_url, decode_responses=True))

link_codes = LinkCodeService(link_store, ttl_seconds=settings.link_code_ttl_seconds)


async def _identity(
    session: AsyncSession,
    platform: IdentityPlatform,
    external_id: str,
) -> UserIdentity | None:
    return await session.scalar(
        select(UserIdentity).where(
            UserIdentity.platform == platform,
            UserIdentity.external_id == external_id,
        )
    )


async def _ensure_integration_identity(
    session: AsyncSession,
    payload: IntegrationIdentity,
) -> tuple[User, UserIdentity]:
    identity = await _identity(session, payload.platform, payload.external_id)
    if identity is not None:
        user = await session.get(User, identity.user_id)
        if user is None:
            raise HTTPException(409, "Linked user no longer exists")
        if payload.username and identity.username != payload.username:
            identity.username = payload.username
        return user, identity

    user = User(display_name=payload.display_name, role=UserRole.PLAYER)
    session.add(user)
    await session.flush()
    identity = UserIdentity(
        user_id=user.id,
        platform=payload.platform,
        external_id=payload.external_id,
        username=payload.username,
    )
    session.add(identity)
    add_audit_log(
        session,
        action="identity.created",
        actor_id=user.id,
        details={"platform": payload.platform, "source": "bot_integration"},
    )
    return user, identity


async def _attach_identity(
    session: AsyncSession,
    payload: LinkCodeConfirm,
) -> LinkCodeConfirmed:
    try:
        code = await link_codes.consume(payload.code, payload.platform)
    except InvalidLinkCode as exc:
        raise HTTPException(status.HTTP_410_GONE, str(exc)) from exc

    conflict = await _identity(session, payload.platform, payload.external_id)
    if conflict is not None and conflict.user_id != code.user_id:
        raise HTTPException(409, "This platform account is already linked")
    existing_platform = await session.scalar(
        select(UserIdentity).where(
            UserIdentity.user_id == code.user_id,
            UserIdentity.platform == payload.platform,
        )
    )
    if existing_platform is not None:
        if existing_platform.external_id != payload.external_id:
            raise HTTPException(409, "User already has another account on this platform")
        identity = existing_platform
        identity.username = payload.username
    else:
        identity = UserIdentity(
            user_id=code.user_id,
            platform=payload.platform,
            external_id=payload.external_id,
            username=payload.username,
        )
        session.add(identity)
        await session.flush()

    add_audit_log(
        session,
        action="identity.linked",
        actor_id=code.user_id,
        details={
            "source_platform": code.source_platform,
            "target_platform": code.target_platform,
            "linked_at": datetime.now(UTC),
        },
    )
    await session.commit()
    await session.refresh(identity)
    return LinkCodeConfirmed(
        user_id=code.user_id,
        identity=UserIdentityRead.model_validate(identity),
    )


@router.get("/me/identities", response_model=list[UserIdentityRead])
async def list_my_identities(
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[UserIdentity]:
    return list(
        await session.scalars(
            select(UserIdentity)
            .where(UserIdentity.user_id == user_id)
            .order_by(UserIdentity.created_at)
        )
    )


@router.post("/account-links/codes", response_model=LinkCodeResponse, status_code=201)
async def issue_link_code(
    payload: LinkCodeIssue,
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> LinkCodeResponse:
    source = await session.scalar(
        select(UserIdentity.id).where(
            UserIdentity.user_id == user_id,
            UserIdentity.platform == payload.source_platform,
        )
    )
    if source is None:
        raise HTTPException(409, "Source platform is not linked to this user")
    if await session.scalar(
        select(UserIdentity.id).where(
            UserIdentity.user_id == user_id,
            UserIdentity.platform == payload.target_platform,
        )
    ):
        raise HTTPException(409, "Target platform is already linked")
    code = await link_codes.issue(user_id, payload.source_platform, payload.target_platform)
    return LinkCodeResponse(
        code=code,
        expires_in=settings.link_code_ttl_seconds,
        target_platform=payload.target_platform,
    )


@router.post("/account-links/confirm", response_model=LinkCodeConfirmed)
async def confirm_link_code(
    payload: LinkCodeConfirm,
    session: AsyncSession = Depends(get_session),
) -> LinkCodeConfirmed:
    return await _attach_identity(session, payload)


@router.delete("/me/identities/{identity_id}", status_code=204)
async def unlink_identity(
    identity_id: UUID,
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    identity = await session.get(UserIdentity, identity_id)
    if identity is None or identity.user_id != user_id:
        raise HTTPException(404, "Identity not found")
    count = await session.scalar(
        select(func.count(UserIdentity.id)).where(UserIdentity.user_id == user_id)
    )
    if (count or 0) <= 1:
        raise HTTPException(409, "The last identity cannot be removed")
    platform = identity.platform
    await session.delete(identity)
    add_audit_log(
        session,
        action="identity.unlinked",
        actor_id=user_id,
        details={"platform": platform},
    )
    await session.commit()


@router.post(
    "/integrations/identities/ensure",
    response_model=UserRead,
    dependencies=[Depends(bot_service_auth)],
)
async def ensure_integration_identity(
    payload: IntegrationIdentity,
    session: AsyncSession = Depends(get_session),
) -> User:
    user, _ = await _ensure_integration_identity(session, payload)
    await session.commit()
    await session.refresh(user)
    return user


@router.post(
    "/integrations/link-codes",
    response_model=LinkCodeResponse,
    dependencies=[Depends(bot_service_auth)],
)
async def issue_integration_link_code(
    payload: IntegrationLinkCodeIssue,
    session: AsyncSession = Depends(get_session),
) -> LinkCodeResponse:
    user, identity = await _ensure_integration_identity(session, payload)
    if payload.target_platform == payload.platform:
        raise HTTPException(422, "Source and target platforms must differ")
    existing = await session.scalar(
        select(UserIdentity.id).where(
            UserIdentity.user_id == user.id,
            UserIdentity.platform == payload.target_platform,
        )
    )
    if existing is not None:
        raise HTTPException(409, "Target platform is already linked")
    code = await link_codes.issue(user.id, identity.platform, payload.target_platform)
    await session.commit()
    return LinkCodeResponse(
        code=code,
        expires_in=settings.link_code_ttl_seconds,
        target_platform=payload.target_platform,
    )


@router.post(
    "/integrations/link-codes/confirm",
    response_model=LinkCodeConfirmed,
    dependencies=[Depends(bot_service_auth)],
)
async def confirm_integration_link_code(
    payload: LinkCodeConfirm,
    session: AsyncSession = Depends(get_session),
) -> LinkCodeConfirmed:
    return await _attach_identity(session, payload)


@router.post(
    "/integrations/identities/unlink",
    status_code=204,
    dependencies=[Depends(bot_service_auth)],
)
async def unlink_integration_identity(
    payload: IntegrationUnlink,
    session: AsyncSession = Depends(get_session),
) -> None:
    source = await _identity(session, payload.source_platform, payload.source_external_id)
    if source is None:
        raise HTTPException(404, "Source identity not found")
    target = await session.scalar(
        select(UserIdentity).where(
            UserIdentity.user_id == source.user_id,
            UserIdentity.platform == payload.target_platform,
        )
    )
    if target is None:
        raise HTTPException(404, "Target identity not found")
    count = await session.scalar(
        select(func.count(UserIdentity.id)).where(UserIdentity.user_id == source.user_id)
    )
    if (count or 0) <= 1:
        raise HTTPException(409, "The last identity cannot be removed")
    await session.delete(target)
    add_audit_log(
        session,
        action="identity.unlinked",
        actor_id=source.user_id,
        details={"platform": payload.target_platform, "source": "bot_integration"},
    )
    await session.commit()
