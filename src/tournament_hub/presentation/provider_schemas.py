from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from tournament_hub.domain.enums import ProviderWebhookStatus, VodProvider


class ProviderWebhookReceiptRead(BaseModel):
    id: UUID
    provider: VodProvider
    event_id: str
    event_type: str
    status: ProviderWebhookStatus
    match_id: UUID | None
    object_id: str
    event_data: dict[str, object]
    error: str
    received_at: datetime
    processed_at: datetime | None
    duplicate: bool = False

    model_config = {"from_attributes": True}


class ProviderAdapterStatusRead(BaseModel):
    provider: VodProvider
    adapter_name: str
    webhook_configured: bool
    clip_completion: str
