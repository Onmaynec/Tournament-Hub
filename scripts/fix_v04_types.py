from pathlib import Path


def replace(path: str, old: str, new: str) -> None:
    file = Path(path)
    text = file.read_text()
    if old not in text:
        raise SystemExit(f"Expected fragment not found in {path}: {old[:80]!r}")
    file.write_text(text.replace(old, new))


replace(
    "apps/discord_bot/main.py",
    "overwrites: dict[discord.Role | discord.Member, discord.PermissionOverwrite] = {",
    "overwrites: dict[\n"
    "        discord.Role | discord.Member | discord.Object, discord.PermissionOverwrite\n"
    "    ] = {",
)
replace(
    "apps/discord_bot/main.py",
    """        for member in list(role.members):
            if member.id not in desired:
                await member.remove_roles(role, reason=f\"Tournament Hub {key} sync\")
        for external_id in desired:
            member = await _member(guild, str(external_id))
            if member is not None and role not in member.roles:
                await member.add_roles(role, reason=f\"Tournament Hub {key} sync\")
""",
    """        for current_member in list(role.members):
            if current_member.id not in desired:
                await current_member.remove_roles(role, reason=f\"Tournament Hub {key} sync\")
        for external_id in desired:
            desired_member = await _member(guild, str(external_id))
            if desired_member is not None and role not in desired_member.roles:
                await desired_member.add_roles(role, reason=f\"Tournament Hub {key} sync\")
""",
)
for field in ("name", "tag", "max_members", "max_substitutes"):
    replace(
        "apps/discord_bot/main.py",
        f"    {field} = discord.ui.TextInput(",
        f"    {field}: discord.ui.TextInput[Any] = discord.ui.TextInput(",
    )
for field in ("name", "slug", "game", "max_participants"):
    old = f"    {field} = discord.ui.TextInput("
    new = f"    {field}: discord.ui.TextInput[Any] = discord.ui.TextInput("
    path = Path("apps/discord_bot/main.py")
    text = path.read_text()
    index = text.find("class TournamentCreateModal")
    before, after = text[:index], text[index:]
    if old not in after:
        raise SystemExit(f"Expected tournament modal field missing: {field}")
    path.write_text(before + after.replace(old, new, 1))

replace(
    "src/tournament_hub/infrastructure/delivery.py",
    "from typing import Any\n",
    "from typing import Any, Awaitable, cast\n",
)
replace(
    "src/tournament_hub/infrastructure/delivery.py",
    "        await self.redis.rpush(self.name, envelope.dumps())\n",
    "        await cast(Awaitable[int], self.redis.rpush(self.name, envelope.dumps()))\n",
)
replace(
    "src/tournament_hub/infrastructure/delivery.py",
    "        item = await self.redis.blpop(self.name, timeout=block_seconds)\n",
    """        item = await cast(
            Awaitable[list[Any] | None],
            self.redis.blpop([self.name], timeout=block_seconds),
        )
""",
)

replace(
    "src/tournament_hub/presentation/routes/oauth.py",
    """    else:
        user = await session.get(User, identity.user_id)
        if user is None:
            raise HTTPException(409, \"Linked Tournament Hub user is missing\")
        identity.username = str(profile.get(\"username\") or \"\")[:128] or None
""",
    """    else:
        linked_user = await session.get(User, identity.user_id)
        if linked_user is None:
            raise HTTPException(409, \"Linked Tournament Hub user is missing\")
        user = linked_user
        identity.username = str(profile.get(\"username\") or \"\")[:128] or None
""",
)

replace(
    "src/tournament_hub/presentation/routes/discord_automation.py",
    """        action=\"discord.config.bot_synced\",
        tournament_id=tournament_id,
""",
    """        action=\"discord.config.bot_synced\",
        actor_id=None,
        tournament_id=tournament_id,
""",
)
replace(
    "src/tournament_hub/presentation/routes/discord_automation.py",
    "    attempts = int(task.get(\"attempts\", 0)) + 1\n",
    """    attempt_value = task.get(\"attempts\", 0)
    attempts = int(attempt_value) + 1 if isinstance(attempt_value, (str, int)) else 1
""",
)
replace(
    "src/tournament_hub/presentation/routes/discord_automation.py",
    """        action=f\"discord.room.{payload.status}\",
        tournament_id=match.tournament_id,
""",
    """        action=f\"discord.room.{payload.status}\",
        actor_id=None,
        tournament_id=match.tournament_id,
""",
)
