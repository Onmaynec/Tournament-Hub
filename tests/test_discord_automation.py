from uuid import uuid4

from tournament_hub.application.discord_automation import (
    channel_name,
    room_task_key,
    tournament_task_key,
)


def test_channel_name_is_discord_safe() -> None:
    value = channel_name(12, "NOVA TEAM", "Красные / Blue")
    assert value.startswith("match-12-")
    assert " " not in value
    assert "/" not in value
    assert len(value) <= 90


def test_channel_name_supports_tbd_slots() -> None:
    assert channel_name(3, None, None) == "match-3-tbd-tbd"


def test_automation_task_keys_are_deterministic() -> None:
    match_id = uuid4()
    tournament_id = uuid4()
    assert room_task_key(match_id) == room_task_key(match_id)
    assert tournament_task_key(tournament_id).endswith(str(tournament_id))
