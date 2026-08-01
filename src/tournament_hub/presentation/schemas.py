from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from tournament_hub.domain.enums import (
    BracketStage,
    IdentityPlatform,
    InvitationStatus,
    MapVetoAction,
    MatchMapStatus,
    MatchStatus,
    NotificationChannel,
    RegistrationStatus,
    RescheduleStatus,
    SeasonStatus,
    SeriesFormat,
    TeamMemberRole,
    TournamentFormat,
    TournamentStatus,
    UserRole,
)


class UserCreate(BaseModel):
    display_name: str = Field(min_length=2, max_length=80)
    role: UserRole = UserRole.PLAYER


class UserRead(BaseModel):
    id: UUID
    display_name: str
    role: UserRole
    rating: int

    model_config = {"from_attributes": True}


class DevTokenRequest(BaseModel):
    user_id: UUID
    role: str = "organizer"


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserIdentityRead(BaseModel):
    id: UUID
    user_id: UUID
    platform: IdentityPlatform
    external_id: str
    username: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class LinkCodeIssue(BaseModel):
    source_platform: IdentityPlatform
    target_platform: IdentityPlatform


class LinkCodeResponse(BaseModel):
    code: str
    expires_in: int
    target_platform: IdentityPlatform


class LinkCodeConfirm(BaseModel):
    code: str = Field(min_length=8, max_length=12)
    platform: IdentityPlatform
    external_id: str = Field(min_length=1, max_length=128)
    username: str | None = Field(default=None, max_length=128)


class LinkCodeConfirmed(BaseModel):
    user_id: UUID
    identity: UserIdentityRead


class IntegrationIdentity(BaseModel):
    platform: IdentityPlatform
    external_id: str = Field(min_length=1, max_length=128)
    username: str | None = Field(default=None, max_length=128)
    display_name: str = Field(min_length=2, max_length=80)


class IntegrationLinkCodeIssue(IntegrationIdentity):
    target_platform: IdentityPlatform


class IntegrationUnlink(BaseModel):
    source_platform: IdentityPlatform
    source_external_id: str = Field(min_length=1, max_length=128)
    target_platform: IdentityPlatform


class TeamCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    tag: str = Field(min_length=2, max_length=12, pattern=r"^[A-Za-z0-9_-]+$")
    captain_id: UUID
    max_members: int = Field(default=5, ge=1, le=20)
    max_substitutes: int = Field(default=2, ge=0, le=10)


class TeamRead(BaseModel):
    id: UUID
    name: str
    tag: str
    captain_id: UUID
    rating: int
    max_members: int
    max_substitutes: int
    roster_locked_at: datetime | None

    model_config = {"from_attributes": True}


class TeamMemberRead(BaseModel):
    id: UUID
    team_id: UUID
    user_id: UUID
    role: TeamMemberRole
    is_substitute: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class TeamInvitationCreate(BaseModel):
    invited_user_id: UUID
    role: TeamMemberRole = TeamMemberRole.PLAYER
    expires_in_hours: int = Field(default=72, ge=1, le=168)


class TeamInvitationRead(BaseModel):
    id: UUID
    token: str
    team_id: UUID
    invited_user_id: UUID
    created_by_id: UUID
    role: TeamMemberRole
    status: InvitationStatus
    expires_at: datetime

    model_config = {"from_attributes": True}


class RosterLockUpdate(BaseModel):
    locked_at: datetime | None


class NotificationPreferenceRead(BaseModel):
    user_id: UUID
    channel: NotificationChannel
    team_updates: bool
    tournament_updates: bool
    match_reminders: bool
    dispute_updates: bool

    model_config = {"from_attributes": True}


class NotificationPreferenceUpdate(BaseModel):
    channel: NotificationChannel | None = None
    team_updates: bool | None = None
    tournament_updates: bool | None = None
    match_reminders: bool | None = None
    dispute_updates: bool | None = None


class TournamentCreate(BaseModel):
    name: str = Field(min_length=3, max_length=160)
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str = ""
    game: str = Field(min_length=2, max_length=80)
    format: TournamentFormat = TournamentFormat.SINGLE_ELIMINATION
    default_series_format: SeriesFormat = SeriesFormat.BO1
    organizer_id: UUID
    season_id: UUID | None = None
    max_participants: int = Field(default=16, ge=2, le=1024)


class TournamentRead(BaseModel):
    id: UUID
    name: str
    slug: str
    description: str
    game: str
    format: TournamentFormat
    default_series_format: SeriesFormat
    status: TournamentStatus
    season_id: UUID | None
    max_participants: int

    model_config = {"from_attributes": True}


class RegistrationCreate(BaseModel):
    team_id: UUID


class RegistrationRead(BaseModel):
    id: UUID
    team_id: UUID
    status: RegistrationStatus
    checked_in: bool
    seed: int | None

    model_config = {"from_attributes": True}


class ResultCreate(BaseModel):
    submitted_by_team_id: UUID
    score_a: int = Field(ge=0, le=99)
    score_b: int = Field(ge=0, le=99)


class DisputeCreate(BaseModel):
    opened_by_team_id: UUID
    reason: str = Field(min_length=3, max_length=80)
    description: str = Field(min_length=10, max_length=4000)


class MatchRead(BaseModel):
    id: UUID
    number: int
    round_number: int
    bracket_stage: BracketStage
    series_format: SeriesFormat
    participant_a_id: UUID | None
    participant_b_id: UUID | None
    winner_id: UUID | None
    score_a: int | None
    score_b: int | None
    status: MatchStatus
    scheduled_at: datetime | None
    check_in_opens_at: datetime | None
    check_in_deadline: datetime | None
    participant_a_checked_in: bool
    participant_b_checked_in: bool
    technical_reason: str | None
    next_match_number: int | None
    next_slot: str | None
    loser_next_match_number: int | None
    loser_next_slot: str | None

    model_config = {"from_attributes": True}


class MapPoolUpdate(BaseModel):
    default_series_format: SeriesFormat
    maps: list[str] = Field(min_length=1, max_length=32)


class MapPoolEntryRead(BaseModel):
    id: UUID
    tournament_id: UUID
    map_name: str
    sort_order: int
    enabled: bool

    model_config = {"from_attributes": True}


class MatchScheduleUpdate(BaseModel):
    scheduled_at: datetime
    series_format: SeriesFormat
    check_in_window_minutes: int = Field(default=30, ge=5, le=180)
    check_in_grace_minutes: int = Field(default=10, ge=0, le=60)


class MatchCheckInCreate(BaseModel):
    team_id: UUID


class MatchMapRead(BaseModel):
    id: UUID
    match_id: UUID
    map_number: int
    map_name: str
    picked_by_team_id: UUID | None
    winner_id: UUID | None
    score_a: int | None
    score_b: int | None
    status: MatchMapStatus

    model_config = {"from_attributes": True}


class MatchVetoActionCreate(BaseModel):
    team_id: UUID | None = None
    map_name: str = Field(min_length=1, max_length=80)


class MatchVetoRead(BaseModel):
    id: UUID
    match_id: UUID
    sequence: int
    team_id: UUID | None
    action: MapVetoAction
    map_name: str

    model_config = {"from_attributes": True}


class MapResultCreate(BaseModel):
    score_a: int = Field(ge=0, le=99)
    score_b: int = Field(ge=0, le=99)

    @model_validator(mode="after")
    def prevent_draw(self) -> "MapResultCreate":
        if self.score_a == self.score_b:
            raise ValueError("A map result cannot be a draw")
        return self


class RescheduleCreate(BaseModel):
    requested_by_team_id: UUID
    proposed_at: datetime
    reason: str = Field(min_length=5, max_length=2000)


class RescheduleResolve(BaseModel):
    approve: bool
    resolution_note: str = Field(default="", max_length=2000)
    check_in_window_minutes: int = Field(default=30, ge=5, le=180)
    check_in_grace_minutes: int = Field(default=10, ge=0, le=60)


class RescheduleRead(BaseModel):
    id: UUID
    match_id: UUID
    requested_by_team_id: UUID
    proposed_at: datetime
    reason: str
    status: RescheduleStatus
    resolved_by_id: UUID | None
    resolution_note: str | None
    resolved_at: datetime | None

    model_config = {"from_attributes": True}


class TechnicalResultCreate(BaseModel):
    winner_id: UUID
    score_a: int = Field(ge=0, le=99)
    score_b: int = Field(ge=0, le=99)
    reason: str = Field(min_length=5, max_length=2000)


class SubstitutionCreate(BaseModel):
    team_id: UUID
    outgoing_user_id: UUID
    incoming_user_id: UUID
    reason: str = Field(min_length=5, max_length=2000)


class SubstitutionRead(BaseModel):
    id: UUID
    match_id: UUID
    team_id: UUID
    outgoing_user_id: UUID
    incoming_user_id: UUID
    approved_by_id: UUID
    reason: str
    created_at: datetime

    model_config = {"from_attributes": True}


class StandingRead(BaseModel):
    position: int
    participant_id: UUID
    name: str
    played: int
    wins: int
    draws: int
    losses: int
    score_for: int
    score_against: int
    score_difference: int
    points: int


class SeasonCreate(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    game: str = Field(min_length=2, max_length=80)
    starts_at: datetime
    ends_at: datetime

    @model_validator(mode="after")
    def validate_dates(self) -> "SeasonCreate":
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be later than starts_at")
        return self


class SeasonRead(BaseModel):
    id: UUID
    name: str
    game: str
    status: SeasonStatus
    starts_at: datetime
    ends_at: datetime

    model_config = {"from_attributes": True}


class PublicTournamentRead(TournamentRead):
    registrations: int
    matches: list[MatchRead]
    standings: list[StandingRead]


class DiscordGuildConfigUpsert(BaseModel):
    guild_id: str = Field(min_length=5, max_length=32)
    category_id: str | None = Field(default=None, max_length=32)
    participant_role_id: str | None = Field(default=None, max_length=32)
    referee_role_id: str | None = Field(default=None, max_length=32)
    finalist_role_id: str | None = Field(default=None, max_length=32)
    champion_role_id: str | None = Field(default=None, max_length=32)
    archive_mode: str = Field(default="archive", pattern=r"^(archive|delete|keep)$")
    enabled: bool = True


class DiscordGuildConfigRead(DiscordGuildConfigUpsert):
    id: UUID
    tournament_id: UUID

    model_config = {"from_attributes": True}


class DiscordRoomRegistration(BaseModel):
    guild_id: str = Field(min_length=5, max_length=32)
    category_id: str | None = Field(default=None, max_length=32)
    channel_id: str | None = Field(default=None, max_length=32)
    status: str = Field(pattern=r"^(pending|active|archived|failed)$")
    last_error: str | None = Field(default=None, max_length=2000)


class DiscordRoomPlan(BaseModel):
    match_id: UUID
    tournament_id: UUID
    tournament_name: str
    match_number: int
    channel_name: str
    guild_id: str
    category_id: str | None
    archive_mode: str
    participant_a_name: str | None
    participant_b_name: str | None
    participant_discord_ids: list[str]
    referee_discord_ids: list[str]
    existing_channel_id: str | None


class DiscordRolePlanRead(BaseModel):
    tournament_id: UUID
    guild_id: str
    participant_role_id: str | None
    referee_role_id: str | None
    finalist_role_id: str | None
    champion_role_id: str | None
    participants: list[str]
    judges: list[str]
    finalists: list[str]
    champions: list[str]


class DeliveryEventCreate(BaseModel):
    user_id: UUID | None = None
    channel: NotificationChannel
    event_type: str
    subject: str = Field(min_length=1, max_length=160)
    version: str = Field(default="1", max_length=32)
    payload: dict[str, object] = Field(default_factory=dict)


class DeliveryEventRead(BaseModel):
    id: UUID
    user_id: UUID | None
    channel: NotificationChannel
    event_type: str
    idempotency_key: str
    status: str
    attempts: int
    next_attempt_at: datetime | None
    last_error: str | None
    delivered_at: datetime | None

    model_config = {"from_attributes": True}


class IntegrationTeamCreate(BaseModel):
    platform: IdentityPlatform
    external_id: str = Field(min_length=1, max_length=128)
    username: str | None = Field(default=None, max_length=128)
    display_name: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=2, max_length=100)
    tag: str = Field(min_length=2, max_length=12, pattern=r"^[A-Za-z0-9_-]+$")
    max_members: int = Field(default=5, ge=1, le=20)
    max_substitutes: int = Field(default=2, ge=0, le=10)


class IntegrationTournamentCreate(BaseModel):
    platform: IdentityPlatform
    external_id: str = Field(min_length=1, max_length=128)
    username: str | None = Field(default=None, max_length=128)
    display_name: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=3, max_length=160)
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    game: str = Field(min_length=2, max_length=80)
    format: TournamentFormat = TournamentFormat.SINGLE_ELIMINATION
    max_participants: int = Field(default=16, ge=2, le=1024)
    description: str = Field(default="", max_length=4000)


class AuthSessionRead(BaseModel):
    user: UserRead
    identities: list[UserIdentityRead]
