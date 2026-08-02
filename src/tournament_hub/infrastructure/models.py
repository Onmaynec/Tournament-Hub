from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tournament_hub.domain.enums import (
    BracketStage,
    DeliveryStatus,
    DiscordRoomStatus,
    IdentityPlatform,
    InvitationStatus,
    MapVetoAction,
    MatchMapStatus,
    MatchStatus,
    NotificationChannel,
    NotificationEventType,
    RegistrationStatus,
    RescheduleStatus,
    SeasonStatus,
    SeriesFormat,
    TeamMemberRole,
    TournamentFormat,
    TournamentStatus,
    UserRole,
)
from tournament_hub.infrastructure.database import Base


def now_utc() -> datetime:
    return datetime.now(UTC)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc, onupdate=now_utc
    )


class User(Base, TimestampMixin):
    __tablename__ = "users"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    display_name: Mapped[str] = mapped_column(String(80), index=True)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), default=UserRole.PLAYER, index=True)
    rating: Mapped[int] = mapped_column(Integer, default=1000)


class UserIdentity(Base, TimestampMixin):
    __tablename__ = "user_identities"
    __table_args__ = (
        UniqueConstraint("platform", "external_id"),
        UniqueConstraint("user_id", "platform"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    platform: Mapped[IdentityPlatform] = mapped_column(Enum(IdentityPlatform), index=True)
    external_id: Mapped[str] = mapped_column(String(128))
    username: Mapped[str | None] = mapped_column(String(128))


class NotificationPreference(Base, TimestampMixin):
    __tablename__ = "notification_preferences"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True
    )
    channel: Mapped[NotificationChannel] = mapped_column(
        Enum(NotificationChannel), default=NotificationChannel.TELEGRAM
    )
    team_updates: Mapped[bool] = mapped_column(Boolean, default=True)
    tournament_updates: Mapped[bool] = mapped_column(Boolean, default=True)
    match_reminders: Mapped[bool] = mapped_column(Boolean, default=True)
    dispute_updates: Mapped[bool] = mapped_column(Boolean, default=True)


class Team(Base, TimestampMixin):
    __tablename__ = "teams"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    tag: Mapped[str] = mapped_column(String(12), unique=True)
    captain_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    rating: Mapped[int] = mapped_column(Integer, default=1000)
    max_members: Mapped[int] = mapped_column(Integer, default=5)
    max_substitutes: Mapped[int] = mapped_column(Integer, default=2)
    roster_locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    members: Mapped[list[TeamMember]] = relationship(
        back_populates="team", cascade="all, delete-orphan"
    )


class TeamMember(Base, TimestampMixin):
    __tablename__ = "team_members"
    __table_args__ = (UniqueConstraint("team_id", "user_id"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    team_id: Mapped[UUID] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[TeamMemberRole] = mapped_column(
        Enum(TeamMemberRole), default=TeamMemberRole.PLAYER, index=True
    )
    is_substitute: Mapped[bool] = mapped_column(Boolean, default=False)
    team: Mapped[Team] = relationship(back_populates="members")


class TeamInvitation(Base, TimestampMixin):
    __tablename__ = "team_invitations"
    __table_args__ = (Index("ix_team_invitations_team_status", "team_id", "status"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    team_id: Mapped[UUID] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    invited_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_by_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    role: Mapped[TeamMemberRole] = mapped_column(Enum(TeamMemberRole))
    status: Mapped[InvitationStatus] = mapped_column(
        Enum(InvitationStatus), default=InvitationStatus.PENDING, index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Season(Base, TimestampMixin):
    __tablename__ = "seasons"
    __table_args__ = (UniqueConstraint("game", "name"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120), index=True)
    game: Mapped[str] = mapped_column(String(80), index=True)
    status: Mapped[SeasonStatus] = mapped_column(
        Enum(SeasonStatus), default=SeasonStatus.DRAFT, index=True
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    tournaments: Mapped[list[Tournament]] = relationship(back_populates="season")


class Tournament(Base, TimestampMixin):
    __tablename__ = "tournaments"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(160), index=True)
    slug: Mapped[str] = mapped_column(String(180), unique=True, index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    game: Mapped[str] = mapped_column(String(80), index=True)
    format: Mapped[TournamentFormat] = mapped_column(Enum(TournamentFormat))
    default_series_format: Mapped[SeriesFormat] = mapped_column(
        Enum(SeriesFormat), default=SeriesFormat.BO1
    )
    status: Mapped[TournamentStatus] = mapped_column(
        Enum(TournamentStatus), default=TournamentStatus.DRAFT, index=True
    )
    organizer_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    season_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("seasons.id", ondelete="SET NULL"), index=True
    )
    max_participants: Mapped[int] = mapped_column(Integer, default=16)
    version: Mapped[int] = mapped_column(Integer, default=1)
    season: Mapped[Season | None] = relationship(back_populates="tournaments")
    registrations: Mapped[list[Registration]] = relationship(
        back_populates="tournament", cascade="all, delete-orphan"
    )
    matches: Mapped[list[Match]] = relationship(
        back_populates="tournament", cascade="all, delete-orphan"
    )
    map_pool: Mapped[list[MapPoolEntry]] = relationship(
        back_populates="tournament", cascade="all, delete-orphan"
    )


class Registration(Base, TimestampMixin):
    __tablename__ = "registrations"
    __table_args__ = (UniqueConstraint("tournament_id", "team_id"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tournament_id: Mapped[UUID] = mapped_column(
        ForeignKey("tournaments.id", ondelete="CASCADE"), index=True
    )
    team_id: Mapped[UUID] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    status: Mapped[RegistrationStatus] = mapped_column(
        Enum(RegistrationStatus), default=RegistrationStatus.SUBMITTED, index=True
    )
    checked_in: Mapped[bool] = mapped_column(Boolean, default=False)
    seed: Mapped[int | None] = mapped_column(Integer)
    tournament: Mapped[Tournament] = relationship(back_populates="registrations")


class Match(Base, TimestampMixin):
    __tablename__ = "matches"
    __table_args__ = (
        UniqueConstraint("tournament_id", "number"),
        Index("ix_matches_tournament_round", "tournament_id", "bracket_stage", "round_number"),
        Index("ix_matches_scheduled_at", "scheduled_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tournament_id: Mapped[UUID] = mapped_column(
        ForeignKey("tournaments.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[int] = mapped_column(Integer)
    round_number: Mapped[int] = mapped_column(Integer)
    bracket_stage: Mapped[BracketStage] = mapped_column(
        Enum(BracketStage), default=BracketStage.WINNERS, index=True
    )
    series_format: Mapped[SeriesFormat] = mapped_column(
        Enum(SeriesFormat), default=SeriesFormat.BO1
    )
    participant_a_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("teams.id", ondelete="SET NULL")
    )
    participant_b_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("teams.id", ondelete="SET NULL")
    )
    winner_id: Mapped[UUID | None] = mapped_column(ForeignKey("teams.id", ondelete="SET NULL"))
    score_a: Mapped[int | None] = mapped_column(Integer)
    score_b: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[MatchStatus] = mapped_column(Enum(MatchStatus), default=MatchStatus.PENDING)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    check_in_opens_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    check_in_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    participant_a_checked_in: Mapped[bool] = mapped_column(Boolean, default=False)
    participant_b_checked_in: Mapped[bool] = mapped_column(Boolean, default=False)
    technical_reason: Mapped[str | None] = mapped_column(Text)
    next_match_number: Mapped[int | None] = mapped_column(Integer)
    next_slot: Mapped[str | None] = mapped_column(String(1))
    loser_next_match_number: Mapped[int | None] = mapped_column(Integer)
    loser_next_slot: Mapped[str | None] = mapped_column(String(1))
    tournament: Mapped[Tournament] = relationship(back_populates="matches")
    maps: Mapped[list[MatchMap]] = relationship(
        back_populates="match", cascade="all, delete-orphan"
    )
    veto_actions: Mapped[list[MatchVeto]] = relationship(
        back_populates="match", cascade="all, delete-orphan"
    )


class MapPoolEntry(Base, TimestampMixin):
    __tablename__ = "map_pool_entries"
    __table_args__ = (UniqueConstraint("tournament_id", "map_name"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tournament_id: Mapped[UUID] = mapped_column(
        ForeignKey("tournaments.id", ondelete="CASCADE"), index=True
    )
    map_name: Mapped[str] = mapped_column(String(80))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    tournament: Mapped[Tournament] = relationship(back_populates="map_pool")


class MatchMap(Base, TimestampMixin):
    __tablename__ = "match_maps"
    __table_args__ = (
        UniqueConstraint("match_id", "map_number"),
        UniqueConstraint("match_id", "map_name"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), index=True)
    map_number: Mapped[int] = mapped_column(Integer)
    map_name: Mapped[str] = mapped_column(String(80))
    picked_by_team_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("teams.id", ondelete="SET NULL")
    )
    winner_id: Mapped[UUID | None] = mapped_column(ForeignKey("teams.id", ondelete="SET NULL"))
    score_a: Mapped[int | None] = mapped_column(Integer)
    score_b: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[MatchMapStatus] = mapped_column(
        Enum(MatchMapStatus), default=MatchMapStatus.PENDING, index=True
    )
    match: Mapped[Match] = relationship(back_populates="maps")


class MatchVeto(Base, TimestampMixin):
    __tablename__ = "match_veto_actions"
    __table_args__ = (
        UniqueConstraint("match_id", "sequence"),
        UniqueConstraint("match_id", "map_name"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    team_id: Mapped[UUID | None] = mapped_column(ForeignKey("teams.id", ondelete="SET NULL"))
    action: Mapped[MapVetoAction] = mapped_column(Enum(MapVetoAction), index=True)
    map_name: Mapped[str] = mapped_column(String(80))
    match: Mapped[Match] = relationship(back_populates="veto_actions")


class MatchRescheduleRequest(Base, TimestampMixin):
    __tablename__ = "match_reschedule_requests"
    __table_args__ = (Index("ix_match_reschedule_match_status", "match_id", "status"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), index=True)
    requested_by_team_id: Mapped[UUID] = mapped_column(
        ForeignKey("teams.id", ondelete="CASCADE"), index=True
    )
    proposed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[RescheduleStatus] = mapped_column(
        Enum(RescheduleStatus), default=RescheduleStatus.PENDING, index=True
    )
    resolved_by_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolution_note: Mapped[str | None] = mapped_column(Text)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MatchSubstitution(Base, TimestampMixin):
    __tablename__ = "match_substitutions"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), index=True)
    team_id: Mapped[UUID] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    outgoing_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    incoming_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    approved_by_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    reason: Mapped[str] = mapped_column(Text)


class MatchResultSubmission(Base, TimestampMixin):
    __tablename__ = "match_result_submissions"
    __table_args__ = (UniqueConstraint("match_id", "submitted_by_team_id"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), index=True)
    submitted_by_team_id: Mapped[UUID] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    score_a: Mapped[int] = mapped_column(Integer)
    score_b: Mapped[int] = mapped_column(Integer)


class Dispute(Base, TimestampMixin):
    __tablename__ = "disputes"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), unique=True
    )
    opened_by_team_id: Mapped[UUID] = mapped_column(ForeignKey("teams.id", ondelete="RESTRICT"))
    reason: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="open", index=True)


class RatingHistory(Base):
    __tablename__ = "rating_history"
    __table_args__ = (Index("ix_rating_history_team_season", "team_id", "season_id"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc, index=True
    )
    team_id: Mapped[UUID] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    opponent_id: Mapped[UUID] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    tournament_id: Mapped[UUID] = mapped_column(
        ForeignKey("tournaments.id", ondelete="CASCADE"), index=True
    )
    match_id: Mapped[UUID] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), index=True)
    season_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("seasons.id", ondelete="SET NULL"), index=True
    )
    old_rating: Mapped[int] = mapped_column(Integer)
    new_rating: Mapped[int] = mapped_column(Integer)
    delta: Mapped[int] = mapped_column(Integer)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc, index=True
    )
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    tournament_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("tournaments.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(String(80), index=True)
    details: Mapped[str] = mapped_column(Text, default="{}")


class RefreshSession(Base, TimestampMixin):
    __tablename__ = "refresh_sessions"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    ip_address: Mapped[str | None] = mapped_column(String(64))


class DiscordGuildConfig(Base, TimestampMixin):
    __tablename__ = "discord_guild_configs"
    __table_args__ = (UniqueConstraint("tournament_id"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tournament_id: Mapped[UUID] = mapped_column(
        ForeignKey("tournaments.id", ondelete="CASCADE"), index=True
    )
    guild_id: Mapped[str] = mapped_column(String(32), index=True)
    category_id: Mapped[str | None] = mapped_column(String(32))
    participant_role_id: Mapped[str | None] = mapped_column(String(32))
    referee_role_id: Mapped[str | None] = mapped_column(String(32))
    finalist_role_id: Mapped[str | None] = mapped_column(String(32))
    champion_role_id: Mapped[str | None] = mapped_column(String(32))
    archive_mode: Mapped[str] = mapped_column(String(24), default="archive")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class DiscordMatchRoom(Base, TimestampMixin):
    __tablename__ = "discord_match_rooms"
    __table_args__ = (UniqueConstraint("match_id"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), index=True
    )
    guild_id: Mapped[str] = mapped_column(String(32), index=True)
    category_id: Mapped[str | None] = mapped_column(String(32))
    channel_id: Mapped[str | None] = mapped_column(String(32), unique=True)
    status: Mapped[DiscordRoomStatus] = mapped_column(
        Enum(DiscordRoomStatus), default=DiscordRoomStatus.PENDING, index=True
    )
    last_error: Mapped[str | None] = mapped_column(Text)


class NotificationOutbox(Base, TimestampMixin):
    __tablename__ = "notification_outbox"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    channel: Mapped[NotificationChannel] = mapped_column(Enum(NotificationChannel), index=True)
    event_type: Mapped[NotificationEventType] = mapped_column(
        Enum(NotificationEventType), index=True
    )
    payload: Mapped[str] = mapped_column(Text, default="{}")
    idempotency_key: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    status: Mapped[DeliveryStatus] = mapped_column(
        Enum(DeliveryStatus), default=DeliveryStatus.PENDING, index=True
    )
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_error: Mapped[str | None] = mapped_column(Text)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
