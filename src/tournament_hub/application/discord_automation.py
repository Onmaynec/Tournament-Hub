from __future__ import annotations

import re
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class DiscordRolePlan:
    participants: tuple[str, ...]
    judges: tuple[str, ...]
    finalists: tuple[str, ...]
    champions: tuple[str, ...]


def channel_name(match_number: int, team_a: str | None, team_b: str | None) -> str:
    parts = [f"match-{match_number}", team_a or "tbd", team_b or "tbd"]
    value = "-".join(parts).lower()
    value = re.sub(r"[^a-z0-9а-яё-]+", "-", value, flags=re.IGNORECASE)
    value = re.sub(r"-{2,}", "-", value).strip("-")
    return value[:90] or f"match-{match_number}"


def room_task_key(match_id: UUID, action: str = "create_room") -> str:
    return f"discord:{action}:{match_id}"


def tournament_task_key(tournament_id: UUID, action: str = "sync_roles") -> str:
    return f"discord:{action}:{tournament_id}"
