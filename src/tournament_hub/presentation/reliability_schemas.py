from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from tournament_hub.domain.enums import (
    BroadcastDestinationStatus,
    BroadcastPlatform,
    ClipExportStatus,
    VodProvider,
    VodSyncStatus,
)


class BroadcastDestinationCreate(BaseModel):
    platform: BroadcastPlatform = BroadcastPlatform.CUSTOM
    label: str = Field(min_length=1, max_length=96)
    stream_url: str = Field(min_length=8, max_length=500)
    priority: int = Field(default=100, ge=0, le=10000)
    status: BroadcastDestinationStatus = BroadcastDestinationStatus.STANDBY
    is_enabled: bool = True
    is_primary: bool = False
    destination_data: dict[str, object] = Field(default_factory=dict)

    @field_validator("stream_url")
    @classmethod
    def validate_stream_url(cls, value: str) -> str:
        if not value.startswith(("https://", "http://", "rtmp://", "rtmps://")):
            raise ValueError("stream_url must use http, https, rtmp or rtmps")
        return value


class BroadcastDestinationHealthUpdate(BaseModel):
    status: BroadcastDestinationStatus
    health_score: int = Field(ge=0, le=100)
    auto_failover: bool = True
    note: str = Field(default="", max_length=1000)


class BroadcastDestinationRead(BaseModel):
    id: UUID
    match_id: UUID
    platform: BroadcastPlatform
    label: str
    stream_url: str
    priority: int
    status: BroadcastDestinationStatus
    is_enabled: bool
    is_primary: bool
    health_score: int
    last_health_at: datetime | None
    last_failure_at: datetime | None
    failure_count: int
    destination_data: dict[str, object]
    created_by_id: UUID | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class PublicBroadcastDestinationRead(BaseModel):
    id: UUID
    platform: BroadcastPlatform
    label: str
    status: BroadcastDestinationStatus
    is_primary: bool
    health_score: int

    model_config = {"from_attributes": True}


class BroadcastFailoverRequest(BaseModel):
    destination_id: UUID | None = None
    note: str = Field(default="", max_length=1000)


class BroadcastFailoverRead(BaseModel):
    previous_destination_id: UUID | None
    active_destination: BroadcastDestinationRead
    automatic: bool


class VodAssetSync(BaseModel):
    provider: VodProvider
    external_id: str = Field(min_length=1, max_length=180)
    vod_url: str = Field(min_length=8, max_length=500)
    title: str = Field(default="", max_length=240)
    duration_seconds: int = Field(ge=1, le=604800)
    sync_status: VodSyncStatus = VodSyncStatus.SYNCED
    sync_error: str = Field(default="", max_length=2000)
    provider_data: dict[str, object] = Field(default_factory=dict)

    @field_validator("vod_url")
    @classmethod
    def validate_vod_url(cls, value: str) -> str:
        if not value.startswith(("https://", "http://")):
            raise ValueError("vod_url must use http or https")
        return value


class VodAssetRead(BaseModel):
    id: UUID
    match_id: UUID
    provider: VodProvider
    external_id: str
    vod_url: str
    title: str
    duration_seconds: int
    sync_status: VodSyncStatus
    synced_at: datetime | None
    sync_error: str
    provider_data: dict[str, object]
    created_by_id: UUID | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ClipExportCreate(BaseModel):
    marker_id: UUID
    vod_asset_id: UUID
    pre_roll_seconds: int = Field(default=8, ge=0, le=300)
    post_roll_seconds: int = Field(default=12, ge=0, le=300)


class ClipExportUpdate(BaseModel):
    status: ClipExportStatus
    clip_url: str = Field(default="", max_length=500)
    provider_job_id: str = Field(default="", max_length=180)
    error: str = Field(default="", max_length=2000)

    @field_validator("clip_url")
    @classmethod
    def validate_clip_url(cls, value: str) -> str:
        if value and not value.startswith(("https://", "http://")):
            raise ValueError("clip_url must use http or https")
        return value


class ClipExportRead(BaseModel):
    id: UUID
    match_id: UUID
    marker_id: UUID
    vod_asset_id: UUID
    status: ClipExportStatus
    start_seconds: int
    end_seconds: int
    clip_url: str
    provider_job_id: str
    error: str
    attempts: int
    next_attempt_at: datetime | None
    leased_at: datetime | None
    lease_owner: str
    adapter_name: str
    last_error_at: datetime | None
    requested_by_id: UUID | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class OverlayTemplateUpsert(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    slug: str = Field(min_length=3, max_length=96)
    theme: str = Field(default="dark", max_length=24)
    layout: str = Field(default="scorebar", max_length=24)
    primary_color: str = Field(default="#0f172a", max_length=16)
    accent_color: str = Field(default="#22d3ee", max_length=16)
    text_color: str = Field(default="#f8fafc", max_length=16)
    logo_url: str = Field(default="", max_length=500)
    sponsor_text: str = Field(default="", max_length=180)
    is_default: bool = False

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not normalized.replace("-", "").replace("_", "").isalnum():
            raise ValueError("slug may contain letters, digits, hyphens and underscores")
        return normalized

    @field_validator("theme")
    @classmethod
    def validate_theme(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"transparent", "dark", "light"}:
            raise ValueError("theme must be transparent, dark or light")
        return normalized

    @field_validator("layout")
    @classmethod
    def validate_layout(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"scorebar", "compact", "lower_third"}:
            raise ValueError("layout must be scorebar, compact or lower_third")
        return normalized

    @field_validator("primary_color", "accent_color", "text_color")
    @classmethod
    def validate_color(cls, value: str) -> str:
        normalized = value.strip().lower()
        if len(normalized) not in {4, 7} or not normalized.startswith("#"):
            raise ValueError("colors must use #RGB or #RRGGBB")
        try:
            int(normalized[1:], 16)
        except ValueError as exc:
            raise ValueError("colors must be hexadecimal") from exc
        return normalized

    @field_validator("logo_url")
    @classmethod
    def validate_logo_url(cls, value: str) -> str:
        if value and not value.startswith(("https://", "http://")):
            raise ValueError("logo_url must use http or https")
        return value


class OverlayTemplateRead(BaseModel):
    id: UUID
    tournament_id: UUID
    name: str
    slug: str
    theme: str
    layout: str
    primary_color: str
    accent_color: str
    text_color: str
    logo_url: str
    sponsor_text: str
    is_default: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class OverlayBindingCreate(BaseModel):
    template_id: UUID


class OverlayBindingRead(BaseModel):
    match_id: UUID
    template: OverlayTemplateRead


class BrandedOverlayRead(BaseModel):
    match_id: UUID
    overlay_slug: str
    template: OverlayTemplateRead | None
    title: str
    subtitle: str
    sponsor_text: str
    participant_a_name: str | None
    participant_a_tag: str | None
    participant_b_name: str | None
    participant_b_tag: str | None
    score_a: int | None
    score_b: int | None
    live_state: str
    active_duration_seconds: int
    primary_destination: PublicBroadcastDestinationRead | None


class ProductionReportRead(BaseModel):
    id: UUID
    match_id: UUID
    version: int
    grade: str
    summary: str
    report_data: dict[str, object]
    generated_by_id: UUID | None
    generated_at: datetime

    model_config = {"from_attributes": True}


class ReliabilityConsoleRead(BaseModel):
    destinations: list[BroadcastDestinationRead]
    vod_assets: list[VodAssetRead]
    clip_exports: list[ClipExportRead]
    overlay_template: OverlayTemplateRead | None
    latest_report: ProductionReportRead | None
