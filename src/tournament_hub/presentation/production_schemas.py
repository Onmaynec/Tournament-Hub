from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from tournament_hub.domain.enums import (
    BroadcastStatus,
    CrewMemberStatus,
    MatchCrewRole,
    MatchLiveState,
    ReplayMarkerType,
    SlaAlertKind,
    SlaAlertStatus,
)
from tournament_hub.presentation.live_schemas import BroadcastRead, LiveMatchConsoleRead


class CrewMemberUpsert(BaseModel):
    role: MatchCrewRole
    notes: str = Field(default="", max_length=2000)


class CrewMemberRead(BaseModel):
    id: UUID
    match_id: UUID
    user_id: UUID
    user_name: str
    role: MatchCrewRole
    status: CrewMemberStatus
    assigned_by_id: UUID
    joined_at: datetime
    left_at: datetime | None
    notes: str


class CrewHandoffCreate(BaseModel):
    to_user_id: UUID
    note: str = Field(default="", max_length=2000)


class CrewHandoffRead(BaseModel):
    id: UUID
    match_id: UUID
    from_user_id: UUID
    from_user_name: str
    to_user_id: UUID
    to_user_name: str
    created_by_id: UUID
    note: str
    handed_off_at: datetime


class ReplayMarkerCreate(BaseModel):
    marker_type: ReplayMarkerType = ReplayMarkerType.HIGHLIGHT
    label: str = Field(min_length=1, max_length=180)
    offset_seconds: int | None = Field(default=None, ge=0)
    map_number: int | None = Field(default=None, ge=1)
    is_public: bool = True
    marker_data: dict[str, object] = Field(default_factory=dict)


class ReplayMarkerRead(BaseModel):
    id: UUID
    match_id: UUID
    marker_type: ReplayMarkerType
    label: str
    offset_seconds: int
    map_number: int | None
    created_by_id: UUID | None
    is_public: bool
    marker_data: dict[str, object]
    created_at: datetime

    model_config = {"from_attributes": True}


class SlaScanRequest(BaseModel):
    check_in_grace_seconds: int = Field(default=300, ge=1, le=86400)
    start_delay_seconds: int = Field(default=600, ge=1, le=86400)
    long_pause_seconds: int = Field(default=300, ge=1, le=86400)
    broadcast_offline_seconds: int = Field(default=120, ge=1, le=86400)


class SlaAlertAction(BaseModel):
    note: str = Field(default="", max_length=2000)


class SlaAlertRead(BaseModel):
    id: UUID
    match_id: UUID
    kind: SlaAlertKind
    status: SlaAlertStatus
    severity: int
    threshold_seconds: int
    observed_seconds: int
    message: str
    opened_at: datetime
    acknowledged_at: datetime | None
    acknowledged_by_id: UUID | None
    resolved_at: datetime | None
    resolved_by_id: UUID | None
    resolution_note: str

    model_config = {"from_attributes": True}


class OverlayUpsert(BaseModel):
    slug: str | None = Field(default=None, min_length=4, max_length=96)
    title: str = Field(default="", max_length=180)
    subtitle: str = Field(default="", max_length=180)
    theme: str = Field(default="transparent", max_length=24)
    show_score: bool = True
    show_timer: bool = True
    show_timeline: bool = False
    sponsor_text: str = Field(default="", max_length=180)

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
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


class OverlayRead(BaseModel):
    id: UUID
    match_id: UUID
    slug: str
    title: str
    subtitle: str
    theme: str
    show_score: bool
    show_timer: bool
    show_timeline: bool
    sponsor_text: str
    updated_by_id: UUID | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProductionConsoleRead(BaseModel):
    live: LiveMatchConsoleRead
    crew: list[CrewMemberRead]
    handoffs: list[CrewHandoffRead]
    replay_markers: list[ReplayMarkerRead]
    sla_alerts: list[SlaAlertRead]
    overlay: OverlayRead | None


class PublicOverlayRead(BaseModel):
    match_id: UUID
    slug: str
    title: str
    subtitle: str
    theme: str
    sponsor_text: str
    show_score: bool
    show_timer: bool
    show_timeline: bool
    participant_a_name: str | None
    participant_a_tag: str | None
    participant_b_name: str | None
    participant_b_tag: str | None
    score_a: int | None
    score_b: int | None
    match_status: str
    live_state: MatchLiveState
    active_duration_seconds: int
    broadcast_status: BroadcastStatus | None
    broadcast: BroadcastRead | None
    replay_markers: list[ReplayMarkerRead]
