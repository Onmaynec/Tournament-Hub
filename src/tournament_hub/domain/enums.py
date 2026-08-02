from enum import StrEnum


class TournamentStatus(StrEnum):
    DRAFT = "draft"
    REGISTRATION_OPEN = "registration_open"
    REGISTRATION_CLOSED = "registration_closed"
    BRACKET_READY = "bracket_ready"
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class TournamentFormat(StrEnum):
    SINGLE_ELIMINATION = "single_elimination"
    DOUBLE_ELIMINATION = "double_elimination"
    ROUND_ROBIN = "round_robin"


class BracketStage(StrEnum):
    WINNERS = "winners"
    LOSERS = "losers"
    GRAND_FINAL = "grand_final"
    RESET_FINAL = "reset_final"
    ROUND_ROBIN = "round_robin"


class RegistrationStatus(StrEnum):
    SUBMITTED = "submitted"
    APPROVED = "approved"
    REJECTED = "rejected"


class MatchStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    RESULT_SUBMITTED = "result_submitted"
    DISPUTED = "disputed"
    COMPLETED = "completed"
    TECHNICAL_WIN = "technical_win"
    CANCELLED = "cancelled"


class SeriesFormat(StrEnum):
    BO1 = "bo1"
    BO3 = "bo3"
    BO5 = "bo5"


class MatchMapStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class MapVetoAction(StrEnum):
    BAN = "ban"
    PICK = "pick"
    DECIDER = "decider"


class RescheduleStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class MatchLiveState(StrEnum):
    NOT_STARTED = "not_started"
    LIVE = "live"
    PAUSED = "paused"
    ENDED = "ended"


class MatchTimelineEventType(StrEnum):
    START = "start"
    PAUSE = "pause"
    RESUME = "resume"
    END = "end"
    NOTE = "note"
    WARNING = "warning"
    PENALTY = "penalty"
    TECHNICAL_ISSUE = "technical_issue"
    BROADCAST = "broadcast"


class BroadcastPlatform(StrEnum):
    TWITCH = "twitch"
    YOUTUBE = "youtube"
    KICK = "kick"
    VK = "vk"
    CUSTOM = "custom"


class BroadcastStatus(StrEnum):
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    LIVE = "live"
    ENDED = "ended"


class UserRole(StrEnum):
    OWNER = "owner"
    ORGANIZER = "organizer"
    JUDGE = "judge"
    CAPTAIN = "captain"
    PLAYER = "player"
    SPECTATOR = "spectator"


class SeasonStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    COMPLETED = "completed"


class IdentityPlatform(StrEnum):
    TELEGRAM = "telegram"
    DISCORD = "discord"
    EMAIL = "email"


class TeamMemberRole(StrEnum):
    CAPTAIN = "captain"
    DEPUTY = "deputy"
    PLAYER = "player"
    SUBSTITUTE = "substitute"


class InvitationStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class NotificationChannel(StrEnum):
    TELEGRAM = "telegram"
    DISCORD = "discord"
    EMAIL = "email"
    NONE = "none"


class NotificationEventType(StrEnum):
    TEAM_UPDATE = "team_update"
    TOURNAMENT_UPDATE = "tournament_update"
    MATCH_REMINDER = "match_reminder"
    DISPUTE_UPDATE = "dispute_update"
    DISCORD_AUTOMATION = "discord_automation"


class DeliveryStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    RETRY = "retry"
    DELIVERED = "delivered"
    DEAD = "dead"


class DiscordRoomStatus(StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    ARCHIVED = "archived"
    FAILED = "failed"


class WizardKind(StrEnum):
    TEAM = "team"
    TOURNAMENT = "tournament"


class WizardStatus(StrEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
