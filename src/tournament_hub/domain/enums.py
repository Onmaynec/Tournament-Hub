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


class UserRole(StrEnum):
    OWNER = "owner"
    ORGANIZER = "organizer"
    JUDGE = "judge"
    CAPTAIN = "captain"
    PLAYER = "player"
    SPECTATOR = "spectator"
