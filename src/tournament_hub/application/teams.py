from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from tournament_hub.domain.enums import TeamMemberRole
from tournament_hub.domain.exceptions import TeamRosterFull, TeamRosterLocked


@dataclass(frozen=True, slots=True)
class RosterMember:
    user_id: UUID
    role: TeamMemberRole


class TeamRosterPolicy:
    """Pure roster rules shared by REST API and future bot handlers."""

    @staticmethod
    def ensure_editable(roster_locked_at: datetime | None, *, now: datetime | None = None) -> None:
        current = now or datetime.now(UTC)
        if roster_locked_at is not None:
            locked_at = (
                roster_locked_at.replace(tzinfo=UTC)
                if roster_locked_at.tzinfo is None
                else roster_locked_at
            )
            if locked_at <= current:
                raise TeamRosterLocked("Team roster is locked")

    @staticmethod
    def ensure_capacity(
        members: list[RosterMember],
        new_role: TeamMemberRole,
        *,
        max_members: int,
        max_substitutes: int,
    ) -> None:
        counts = Counter(member.role for member in members)
        if new_role == TeamMemberRole.SUBSTITUTE:
            if counts[TeamMemberRole.SUBSTITUTE] >= max_substitutes:
                raise TeamRosterFull("Substitute limit reached")
            return
        active = sum(
            counts[role]
            for role in (
                TeamMemberRole.CAPTAIN,
                TeamMemberRole.DEPUTY,
                TeamMemberRole.PLAYER,
            )
        )
        if active >= max_members:
            raise TeamRosterFull("Main roster limit reached")

    @staticmethod
    def ensure_unique_user(members: list[RosterMember], user_id: UUID) -> None:
        if any(member.user_id == user_id for member in members):
            raise ValueError("User is already a team member")
