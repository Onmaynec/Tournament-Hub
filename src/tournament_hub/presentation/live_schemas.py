from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from tournament_hub.domain.enums import (
    BroadcastPlatform,
    BroadcastStatus,
    MatchLiveState,
    MatchTimelineEventType,
)
from tournament_hub.presentation.schemas import (
    MatchMapRead,
    MatchRead,
    MatchVetoRead,
    TournamentRead,
)


class RefereeAssignmentUpsert(BaseModel):
    referee_id: UUID
    notes: str = Field(default="", max_length=2000)


class RefereeAssignmentRead(BaseModel):
    id: UUID
    match_id: UUID
    referee_id: UUID
    referee_name: str
    assigned_by_id: UUID
    notes: str


class LiveSessionRead(BaseModel):
    id: UUID | None
    match_id: UUID
    state: MatchLiveState
    started_at: datetime | None
    paused_at: datetime | None
    ended_at: datetime | None
    total_pause_seconds: int
    active_duration_seconds: int
    updated_by_id: UUID | None


class LiveActionCreate(BaseModel):
    note: str = Field(default="", max_length=2000)


class BroadcastUpsert(BaseModel):
    platform: BroadcastPlatform = BroadcastPlatform.CUSTOM
    stream_url: str = Field(min_length=8, max_length=500)
    title: str = Field(default="", max_length=180)
    language: str = Field(default="en", min_length=2, max_length=16)
    caster_names: str = Field(default="", max_length=500)
    status: BroadcastStatus = BroadcastStatus.SCHEDULED
    is_featured: bool = False

    @field_validator("stream_url")
    @classmethod
    def validate_stream_url(cls, value: str) -> str:
        if not value.startswith(("https://", "http://")):
            raise ValueError("stream_url must use http or https")
        return value


class BroadcastRead(BaseModel):
    id: UUID
    match_id: UUID
    platform: BroadcastPlatform
    stream_url: str
    title: str
    language: str
    caster_names: str
    status: BroadcastStatus
    is_featured: bool
    started_at: datetime | None
    ended_at: datetime | None

    model_config = {"from_attributes": True}


class TimelineEventCreate(BaseModel):
    event_type: MatchTimelineEventType
    note: str = Field(default="", max_length=4000)
    event_data: dict[str, object] = Field(default_factory=dict)


class TimelineEventRead(BaseModel):
    id: UUID
    match_id: UUID
    sequence: int
    event_type: MatchTimelineEventType
    created_by_id: UUID | None
    note: str
    event_data: dict[str, object]
    occurred_at: datetime

    model_config = {"from_attributes": True}


class PublicTimelineEventRead(BaseModel):
    sequence: int
    event_type: MatchTimelineEventType
    note: str
    occurred_at: datetime


class LiveMatchConsoleRead(BaseModel):
    tournament: TournamentRead
    match: MatchRead
    participant_a_name: str | None
    participant_a_tag: str | None
    participant_b_name: str | None
    participant_b_tag: str | None
    referee: RefereeAssignmentRead | None
    session: LiveSessionRead
    broadcast: BroadcastRead | None
    maps: list[MatchMapRead]
    veto: list[MatchVetoRead]
    timeline: list[TimelineEventRead]


class PublicMatchCenterRead(BaseModel):
    tournament: TournamentRead
    match: MatchRead
    participant_a_name: str | None
    participant_a_tag: str | None
    participant_b_name: str | None
    participant_b_tag: str | None
    referee_name: str | None
    session: LiveSessionRead
    broadcast: BroadcastRead | None
    maps: list[MatchMapRead]
    veto: list[MatchVetoRead]
    timeline: list[PublicTimelineEventRead]


class TournamentLiveAnalyticsRead(BaseModel):
    sessions: int
    live_matches: int
    paused_matches: int
    ended_matches: int
    average_active_seconds: int
    total_pause_seconds: int
    no_show_matches: int
    reschedule_requests: int
    technical_results: int
    timeline_incidents: int
    featured_broadcasts: int
