from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from tournament_hub.application.teams import RosterMember, TeamRosterPolicy
from tournament_hub.domain.enums import TeamMemberRole
from tournament_hub.domain.exceptions import TeamRosterFull, TeamRosterLocked


def test_main_roster_capacity() -> None:
    members = [
        RosterMember(uuid4(), TeamMemberRole.CAPTAIN),
        RosterMember(uuid4(), TeamMemberRole.PLAYER),
    ]
    with pytest.raises(TeamRosterFull):
        TeamRosterPolicy.ensure_capacity(
            members,
            TeamMemberRole.DEPUTY,
            max_members=2,
            max_substitutes=1,
        )


def test_substitute_capacity_is_separate() -> None:
    members = [
        RosterMember(uuid4(), TeamMemberRole.CAPTAIN),
        RosterMember(uuid4(), TeamMemberRole.SUBSTITUTE),
    ]
    with pytest.raises(TeamRosterFull):
        TeamRosterPolicy.ensure_capacity(
            members,
            TeamMemberRole.SUBSTITUTE,
            max_members=5,
            max_substitutes=1,
        )


def test_future_roster_lock_allows_changes() -> None:
    TeamRosterPolicy.ensure_editable(
        datetime.now(UTC) + timedelta(hours=1),
        now=datetime.now(UTC),
    )


def test_active_roster_lock_blocks_changes() -> None:
    with pytest.raises(TeamRosterLocked):
        TeamRosterPolicy.ensure_editable(
            datetime.now(UTC) - timedelta(seconds=1),
            now=datetime.now(UTC),
        )


def test_duplicate_member_is_rejected() -> None:
    user_id = uuid4()
    with pytest.raises(ValueError):
        TeamRosterPolicy.ensure_unique_user(
            [RosterMember(user_id, TeamMemberRole.PLAYER)],
            user_id,
        )
