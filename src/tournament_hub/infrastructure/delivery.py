from __future__ import annotations

import asyncio
import json
import smtplib
from collections.abc import Awaitable
from email.message import EmailMessage
from typing import Any, cast

import httpx
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.delivery import DeliveryEnvelope
from tournament_hub.domain.enums import IdentityPlatform, NotificationChannel
from tournament_hub.infrastructure.config import get_settings
from tournament_hub.infrastructure.models import UserIdentity

settings = get_settings()


class PermanentDeliveryError(RuntimeError):
    pass


class NotificationQueue:
    def __init__(self, redis: Redis, *, name: str | None = None) -> None:
        self.redis = redis
        self.name = name or settings.delivery_queue_name

    async def push(self, envelope: DeliveryEnvelope) -> None:
        await cast(Awaitable[int], self.redis.rpush(self.name, envelope.dumps()))

    async def pop(self, block_seconds: int = 5) -> DeliveryEnvelope | None:
        item = await cast(
            Awaitable[list[Any] | None],
            self.redis.blpop([self.name], timeout=block_seconds),
        )
        if not item:
            return None
        _, raw = item
        return DeliveryEnvelope.loads(raw)


async def _identity(
    session: AsyncSession,
    user_id: object,
    platform: IdentityPlatform,
) -> UserIdentity:
    identity = await session.scalar(
        select(UserIdentity).where(
            UserIdentity.user_id == user_id,
            UserIdentity.platform == platform,
        )
    )
    if identity is None:
        raise PermanentDeliveryError(f"User has no {platform} identity")
    return identity


async def deliver(
    session: AsyncSession,
    envelope: DeliveryEnvelope,
) -> None:
    if envelope.channel == NotificationChannel.NONE:
        raise PermanentDeliveryError("Notifications are disabled")
    if envelope.channel == NotificationChannel.DISCORD:
        await _deliver_discord(session, envelope)
    elif envelope.channel == NotificationChannel.TELEGRAM:
        await _deliver_telegram(session, envelope)
    elif envelope.channel == NotificationChannel.EMAIL:
        await _deliver_email(session, envelope)
    else:  # pragma: no cover - exhaustive guard
        raise PermanentDeliveryError("Unsupported notification channel")


async def _deliver_discord(session: AsyncSession, envelope: DeliveryEnvelope) -> None:
    if envelope.user_id is None:
        raise PermanentDeliveryError("Discord delivery requires a user")
    if not settings.discord_bot_token:
        raise PermanentDeliveryError("DISCORD_BOT_TOKEN is not configured")
    identity = await _identity(session, envelope.user_id, IdentityPlatform.DISCORD)
    headers = {"Authorization": f"Bot {settings.discord_bot_token}"}
    async with httpx.AsyncClient(timeout=15, headers=headers) as client:
        dm = await client.post(
            "https://discord.com/api/v10/users/@me/channels",
            json={"recipient_id": identity.external_id},
        )
        if dm.status_code in {401, 403, 404}:
            raise PermanentDeliveryError(f"Discord DM unavailable: HTTP {dm.status_code}")
        dm.raise_for_status()
        channel_id = dm.json()["id"]
        response = await client.post(
            f"https://discord.com/api/v10/channels/{channel_id}/messages",
            json={"content": str(envelope.payload.get("message", "Tournament Hub update"))},
        )
        if response.status_code in {401, 403, 404}:
            raise PermanentDeliveryError(f"Discord send rejected: HTTP {response.status_code}")
        response.raise_for_status()


async def _deliver_telegram(session: AsyncSession, envelope: DeliveryEnvelope) -> None:
    if envelope.user_id is None:
        raise PermanentDeliveryError("Telegram delivery requires a user")
    if not settings.telegram_bot_token:
        raise PermanentDeliveryError("TELEGRAM_BOT_TOKEN is not configured")
    identity = await _identity(session, envelope.user_id, IdentityPlatform.TELEGRAM)
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(
            f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
            json={
                "chat_id": identity.external_id,
                "text": str(envelope.payload.get("message", "Tournament Hub update")),
                "parse_mode": "HTML",
            },
        )
        data: dict[str, Any] = response.json() if response.content else {}
        if response.status_code in {400, 401, 403, 404} or data.get("ok") is False:
            raise PermanentDeliveryError(
                f"Telegram send rejected: {json.dumps(data, ensure_ascii=False)[:300]}"
            )
        response.raise_for_status()


async def _deliver_email(session: AsyncSession, envelope: DeliveryEnvelope) -> None:
    if envelope.user_id is None:
        raise PermanentDeliveryError("Email delivery requires a user")
    if not settings.smtp_host:
        raise PermanentDeliveryError("SMTP_HOST is not configured")
    identity = await _identity(session, envelope.user_id, IdentityPlatform.EMAIL)
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = identity.external_id
    message["Subject"] = str(envelope.payload.get("subject", "Tournament Hub"))
    message.set_content(str(envelope.payload.get("message", "Tournament Hub update")))

    def send() -> None:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
            smtp.starttls()
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(message)

    await asyncio.to_thread(send)
