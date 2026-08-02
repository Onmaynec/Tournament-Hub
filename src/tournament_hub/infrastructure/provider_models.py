from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from tournament_hub.domain.enums import ProviderWebhookStatus, VodProvider
from tournament_hub.infrastructure.database import Base
from tournament_hub.infrastructure.models import now_utc


class ProviderWebhookEvent(Base):
    __tablename__ = "provider_webhook_events"
    __table_args__ = (
        UniqueConstraint("provider", "event_id"),
        Index("ix_provider_webhook_match_received", "match_id", "received_at"),
        Index("ix_provider_webhook_status_received", "status", "received_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    provider: Mapped[VodProvider] = mapped_column(Enum(VodProvider), index=True)
    event_id: Mapped[str] = mapped_column(String(180))
    event_type: Mapped[str] = mapped_column(String(96), index=True)
    status: Mapped[ProviderWebhookStatus] = mapped_column(
        Enum(ProviderWebhookStatus),
        default=ProviderWebhookStatus.RECEIVED,
        index=True,
    )
    signature_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    payload_sha256: Mapped[str] = mapped_column(String(64))
    match_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("matches.id", ondelete="SET NULL"),
        index=True,
    )
    object_id: Mapped[str] = mapped_column(String(180), default="")
    event_data: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    error: Mapped[str] = mapped_column(Text, default="")
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now_utc,
        index=True,
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
