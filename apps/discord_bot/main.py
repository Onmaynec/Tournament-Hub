from __future__ import annotations

import asyncio
from typing import Any
from uuid import UUID

import discord
import httpx
from discord import app_commands

from tournament_hub.infrastructure.config import get_settings

settings = get_settings()


class TournamentClient(discord.Client):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.members = True
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)
        self.automation_task: asyncio.Task[None] | None = None

    async def setup_hook(self) -> None:
        await self.tree.sync()


client = TournamentClient()


def service_headers() -> dict[str, str]:
    return {"X-Bot-Service-Token": settings.bot_service_token}


async def api_get(path: str, *, service: bool = False) -> object:
    async with httpx.AsyncClient(timeout=15) as http:
        response = await http.get(
            f"{settings.api_base_url}{path}",
            headers=service_headers() if service else None,
        )
        response.raise_for_status()
        return response.json()


async def api_post(path: str, payload: dict[str, object] | None = None) -> object:
    async with httpx.AsyncClient(timeout=15) as http:
        response = await http.post(
            f"{settings.api_base_url}{path}",
            json=payload or {},
            headers=service_headers(),
        )
        response.raise_for_status()
        return response.json() if response.content else {}


async def api_put(path: str, payload: dict[str, object]) -> object:
    async with httpx.AsyncClient(timeout=15) as http:
        response = await http.put(
            f"{settings.api_base_url}{path}",
            json=payload,
            headers=service_headers(),
        )
        response.raise_for_status()
        return response.json() if response.content else {}


def discord_identity(user: discord.User | discord.Member) -> dict[str, object]:
    return {
        "platform": "discord",
        "external_id": str(user.id),
        "username": str(user),
        "display_name": user.display_name,
    }


class MatchRoomView(discord.ui.View):
    def __init__(self, match_id: str, referee_role_id: str | None = None) -> None:
        super().__init__(timeout=None)
        self.match_id = match_id
        self.referee_role_id = referee_role_id

    @discord.ui.button(label="Готовы", emoji="✅", style=discord.ButtonStyle.success)
    async def ready(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.send_message(
            f"✅ {interaction.user.mention} подтвердил готовность команды.",
        )

    @discord.ui.button(label="Отправить результат", emoji="🏁", style=discord.ButtonStyle.primary)
    async def result(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.send_message(
            "Используйте web-панель или API отправки результата. "
            f"ID матча: `{self.match_id}`",
            ephemeral=True,
        )

    @discord.ui.button(label="Позвать судью", emoji="⚖️", style=discord.ButtonStyle.danger)
    async def judge(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        mention = f"<@&{self.referee_role_id}>" if self.referee_role_id else "Судьи"
        await interaction.response.send_message(
            f"⚖️ {mention}, требуется помощь в матче `{self.match_id}`."
        )


async def _guild(guild_id: str) -> discord.Guild:
    guild = client.get_guild(int(guild_id))
    if guild is None:
        guild = await client.fetch_guild(int(guild_id))
    return guild


async def _member(guild: discord.Guild, external_id: str) -> discord.Member | None:
    member = guild.get_member(int(external_id))
    if member is not None:
        return member
    try:
        return await guild.fetch_member(int(external_id))
    except discord.NotFound:
        return None


async def _ensure_role(
    guild: discord.Guild,
    role_id: str | None,
    name: str,
) -> discord.Role:
    if role_id:
        role = guild.get_role(int(role_id))
        if role is not None:
            return role
    existing = discord.utils.get(guild.roles, name=name)
    if existing is not None:
        return existing
    return await guild.create_role(name=name, reason="Tournament Hub automation")


async def _ensure_config_resources(tournament_id: str, guild: discord.Guild) -> dict[str, Any]:
    raw = await api_get(
        f"/integrations/discord/tournaments/{tournament_id}/config",
        service=True,
    )
    if not isinstance(raw, dict):
        raise RuntimeError("Discord configuration response is invalid")
    category = guild.get_channel(int(raw["category_id"])) if raw.get("category_id") else None
    if not isinstance(category, discord.CategoryChannel):
        category = await guild.create_category(
            f"🏆 {tournament_id[:8]}",
            reason="Tournament Hub tournament category",
        )
    suffix = tournament_id[:8]
    participant = await _ensure_role(
        guild, raw.get("participant_role_id"), f"Tournament Player {suffix}"
    )
    referee = await _ensure_role(
        guild, raw.get("referee_role_id"), f"Tournament Referee {suffix}"
    )
    finalist = await _ensure_role(
        guild, raw.get("finalist_role_id"), f"Tournament Finalist {suffix}"
    )
    champion = await _ensure_role(
        guild, raw.get("champion_role_id"), f"Tournament Champion {suffix}"
    )
    payload: dict[str, object] = {
        "guild_id": str(guild.id),
        "category_id": str(category.id),
        "participant_role_id": str(participant.id),
        "referee_role_id": str(referee.id),
        "finalist_role_id": str(finalist.id),
        "champion_role_id": str(champion.id),
        "archive_mode": raw.get("archive_mode", "archive"),
        "enabled": True,
    }
    await api_put(f"/integrations/discord/tournaments/{tournament_id}/config", payload)
    return payload


async def create_match_room(match_id: str) -> None:
    raw = await api_get(f"/integrations/discord/matches/{match_id}/room-plan", service=True)
    if not isinstance(raw, dict):
        return
    guild = await _guild(str(raw["guild_id"]))
    config = await _ensure_config_resources(str(raw["tournament_id"]), guild)
    existing_id = raw.get("existing_channel_id")
    if existing_id and guild.get_channel(int(existing_id)) is not None:
        return
    category = guild.get_channel(int(config["category_id"]))
    if not isinstance(category, discord.CategoryChannel):
        raise RuntimeError("Tournament category is unavailable")

    overwrites: dict[
        discord.Role | discord.Member | discord.Object, discord.PermissionOverwrite
    ] = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
    }
    bot_member = guild.me
    if bot_member is not None:
        overwrites[bot_member] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            manage_channels=True,
        )
    participant_ids = list(raw.get("participant_discord_ids", []))
    referee_ids = list(raw.get("referee_discord_ids", []))
    for external_id in [*participant_ids, *referee_ids]:
        member = await _member(guild, str(external_id))
        if member is not None:
            overwrites[member] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
            )
    referee = guild.get_role(int(config["referee_role_id"]))
    if referee is not None:
        overwrites[referee] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            manage_messages=True,
        )
    channel = await category.create_text_channel(
        str(raw["channel_name"]),
        overwrites=overwrites,
        reason="Tournament Hub match room",
        topic=f"Tournament Hub match {match_id}",
    )
    embed = discord.Embed(
        title=f"⚔️ Матч #{raw['match_number']}",
        description=(
            f"**{raw.get('participant_a_name') or 'TBD'}** vs "
            f"**{raw.get('participant_b_name') or 'TBD'}**\n\n"
            "Подтвердите готовность и используйте кнопки ниже."
        ),
        colour=discord.Colour.blurple(),
    )
    embed.set_footer(text=f"Tournament Hub · {raw['tournament_name']}")
    await channel.send(
        embed=embed,
        view=MatchRoomView(match_id, config.get("referee_role_id")),
    )
    await api_put(
        f"/integrations/discord/matches/{match_id}/room",
        {
            "guild_id": str(guild.id),
            "category_id": str(category.id),
            "channel_id": str(channel.id),
            "status": "active",
            "last_error": None,
        },
    )


async def archive_match_room(match_id: str) -> None:
    raw = await api_get(f"/integrations/discord/matches/{match_id}/room-plan", service=True)
    if not isinstance(raw, dict) or not raw.get("existing_channel_id"):
        return
    guild = await _guild(str(raw["guild_id"]))
    channel = guild.get_channel(int(raw["existing_channel_id"]))
    if not isinstance(channel, discord.TextChannel):
        return
    mode = str(raw.get("archive_mode", "archive"))
    if mode == "delete":
        await channel.delete(reason="Tournament Hub match completed")
        channel_id: str | None = None
    elif mode == "archive":
        await channel.edit(
            name=f"archived-{channel.name}"[:100],
            reason="Tournament Hub match completed",
        )
        await channel.set_permissions(guild.default_role, view_channel=False, send_messages=False)
        channel_id = str(channel.id)
    else:
        channel_id = str(channel.id)
    await api_put(
        f"/integrations/discord/matches/{match_id}/room",
        {
            "guild_id": str(guild.id),
            "category_id": str(channel.category_id) if channel_id else raw.get("category_id"),
            "channel_id": channel_id,
            "status": "archived",
            "last_error": None,
        },
    )


async def sync_roles(tournament_id: str) -> None:
    raw = await api_get(
        f"/integrations/discord/tournaments/{tournament_id}/role-plan",
        service=True,
    )
    if not isinstance(raw, dict):
        return
    guild = await _guild(str(raw["guild_id"]))
    config = await _ensure_config_resources(tournament_id, guild)
    assignments = (
        ("participants", config["participant_role_id"]),
        ("judges", config["referee_role_id"]),
        ("finalists", config["finalist_role_id"]),
        ("champions", config["champion_role_id"]),
    )
    for key, role_id in assignments:
        role = guild.get_role(int(role_id))
        if role is None:
            continue
        desired = {int(value) for value in raw.get(key, [])}
        for current_member in list(role.members):
            if current_member.id not in desired:
                await current_member.remove_roles(role, reason=f"Tournament Hub {key} sync")
        for external_id in desired:
            desired_member = await _member(guild, str(external_id))
            if desired_member is not None and role not in desired_member.roles:
                await desired_member.add_roles(role, reason=f"Tournament Hub {key} sync")


async def automation_loop() -> None:
    await client.wait_until_ready()
    while not client.is_closed():
        task: object = {}
        try:
            task = await api_get("/integrations/discord/tasks/next", service=True)
            if isinstance(task, dict) and task:
                action = task.get("action")
                if action == "create_room":
                    await create_match_room(str(task["match_id"]))
                elif action == "archive_room":
                    await archive_match_room(str(task["match_id"]))
                elif action == "sync_roles":
                    await sync_roles(str(task["tournament_id"]))
            else:
                await asyncio.sleep(3)
        except Exception as exc:
            print(f"Discord automation error: {exc}")
            if isinstance(task, dict) and task:
                try:
                    await api_post("/integrations/discord/tasks/requeue", task)
                except Exception as requeue_error:
                    print(f"Discord task requeue error: {requeue_error}")
            await asyncio.sleep(5)


@client.event
async def on_ready() -> None:
    print(f"Tournament Hub Discord bot connected as {client.user}")
    if client.automation_task is None or client.automation_task.done():
        client.automation_task = asyncio.create_task(automation_loop())


@client.tree.command(name="discord_configure", description="Настроить Discord для турнира")
@app_commands.default_permissions(manage_guild=True)
async def discord_configure(interaction: discord.Interaction, tournament_id: str) -> None:
    if interaction.guild is None or not valid_uuid(tournament_id):
        await interaction.response.send_message(
            "Команда доступна на сервере с UUID турнира.",
            ephemeral=True,
        )
        return
    await interaction.response.defer(ephemeral=True)
    category = await interaction.guild.create_category(
        f"🏆 Tournament {tournament_id[:8]}",
        reason="Tournament Hub configuration",
    )
    participant = await _ensure_role(
        interaction.guild,
        None,
        f"Tournament Player {tournament_id[:8]}",
    )
    referee = await _ensure_role(interaction.guild, None, f"Tournament Referee {tournament_id[:8]}")
    finalist = await _ensure_role(
        interaction.guild,
        None,
        f"Tournament Finalist {tournament_id[:8]}",
    )
    champion = await _ensure_role(
        interaction.guild,
        None,
        f"Tournament Champion {tournament_id[:8]}",
    )
    await api_put(
        f"/integrations/discord/tournaments/{tournament_id}/config",
        {
            "guild_id": str(interaction.guild.id),
            "category_id": str(category.id),
            "participant_role_id": str(participant.id),
            "referee_role_id": str(referee.id),
            "finalist_role_id": str(finalist.id),
            "champion_role_id": str(champion.id),
            "archive_mode": "archive",
            "enabled": True,
        },
    )
    await interaction.followup.send("✅ Категория и роли турнира созданы.", ephemeral=True)


@client.tree.command(name="discord_sync", description="Синхронизировать комнаты и роли")
@app_commands.default_permissions(manage_guild=True)
async def discord_sync(interaction: discord.Interaction, tournament_id: str) -> None:
    await interaction.response.defer(ephemeral=True)
    data = await api_post(f"/integrations/discord/tournaments/{tournament_id}/sync")
    queued = data.get("queued", 0) if isinstance(data, dict) else 0
    await interaction.followup.send(f"🔄 В очередь добавлено задач: {queued}.", ephemeral=True)


class TeamCreateModal(discord.ui.Modal, title="Создать команду"):
    name: discord.ui.TextInput[Any] = discord.ui.TextInput(
        label="Название", min_length=2, max_length=100
    )
    tag: discord.ui.TextInput[Any] = discord.ui.TextInput(label="Тег", min_length=2, max_length=12)
    max_members: discord.ui.TextInput[Any] = discord.ui.TextInput(
        label="Игроков в основе", default="5", max_length=2
    )
    max_substitutes: discord.ui.TextInput[Any] = discord.ui.TextInput(
        label="Запасных", default="2", max_length=2
    )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        payload = discord_identity(interaction.user) | {
            "name": self.name.value,
            "tag": self.tag.value,
            "max_members": int(self.max_members.value),
            "max_substitutes": int(self.max_substitutes.value),
        }
        data = await api_post("/integrations/wizards/teams", payload)
        if not isinstance(data, dict):
            await interaction.response.send_message(
                "Не удалось создать команду.",
                ephemeral=True,
            )
            return
        await interaction.response.send_message(
            f"✅ Команда **{data['name']} [{data['tag']}]** создана.",
            ephemeral=True,
        )


@client.tree.command(name="team_create", description="Пошагово создать команду")
async def team_create(interaction: discord.Interaction) -> None:
    await interaction.response.send_modal(TeamCreateModal())


class TournamentCreateModal(discord.ui.Modal, title="Создать турнир"):
    name: discord.ui.TextInput[Any] = discord.ui.TextInput(
        label="Название", min_length=3, max_length=160
    )
    slug: discord.ui.TextInput[Any] = discord.ui.TextInput(
        label="Slug", placeholder="weekend-cup", max_length=180
    )
    game: discord.ui.TextInput[Any] = discord.ui.TextInput(
        label="Игра", min_length=2, max_length=80
    )
    max_participants: discord.ui.TextInput[Any] = discord.ui.TextInput(
        label="Максимум команд", default="16", max_length=4
    )

    def __init__(self, tournament_format: str) -> None:
        super().__init__()
        self.tournament_format = tournament_format

    async def on_submit(self, interaction: discord.Interaction) -> None:
        payload = discord_identity(interaction.user) | {
            "name": self.name.value,
            "slug": self.slug.value,
            "game": self.game.value,
            "format": self.tournament_format,
            "max_participants": int(self.max_participants.value),
            "description": "Создан через Discord FSM Tournament Hub",
        }
        data = await api_post("/integrations/wizards/tournaments", payload)
        if not isinstance(data, dict):
            await interaction.response.send_message(
                "Не удалось создать турнир.",
                ephemeral=True,
            )
            return
        await interaction.response.send_message(
            f"✅ Турнир **{data['name']}** создан. ID: `{data['id']}`",
            ephemeral=True,
        )


@client.tree.command(name="tournament_create", description="Пошагово создать турнир")
@app_commands.choices(
    tournament_format=[
        app_commands.Choice(name="Single Elimination", value="single_elimination"),
        app_commands.Choice(name="Double Elimination", value="double_elimination"),
        app_commands.Choice(name="Round Robin", value="round_robin"),
    ]
)
async def tournament_create(
    interaction: discord.Interaction,
    tournament_format: app_commands.Choice[str],
) -> None:
    await interaction.response.send_modal(TournamentCreateModal(tournament_format.value))


@client.tree.command(name="profile", description="Показать единый профиль Tournament Hub")
async def profile(interaction: discord.Interaction) -> None:
    await interaction.response.defer(ephemeral=True)
    data = await api_post("/integrations/identities/ensure", discord_identity(interaction.user))
    if not isinstance(data, dict):
        await interaction.followup.send("Не удалось загрузить профиль.", ephemeral=True)
        return
    embed = discord.Embed(title="👤 Единый профиль", colour=discord.Colour.blurple())
    embed.add_field(name="Имя", value=data["display_name"], inline=True)
    embed.add_field(name="Рейтинг", value=str(data["rating"]), inline=True)
    embed.add_field(name="UUID", value=f"`{data['id']}`", inline=False)
    await interaction.followup.send(embed=embed, ephemeral=True)


@client.tree.command(name="link", description="Подтвердить одноразовый код привязки")
@app_commands.describe(code="Код, полученный в Telegram")
async def link(interaction: discord.Interaction, code: str) -> None:
    await interaction.response.defer(ephemeral=True)
    await api_post(
        "/integrations/link-codes/confirm",
        {
            "code": code,
            "platform": "discord",
            "external_id": str(interaction.user.id),
            "username": str(interaction.user),
        },
    )
    await interaction.followup.send("✅ Discord успешно привязан.", ephemeral=True)


@client.tree.command(name="link_telegram", description="Получить код привязки Telegram")
async def link_telegram(interaction: discord.Interaction) -> None:
    await interaction.response.defer(ephemeral=True)
    data = await api_post(
        "/integrations/link-codes",
        discord_identity(interaction.user) | {"target_platform": "telegram"},
    )
    if not isinstance(data, dict):
        await interaction.followup.send("Не удалось создать код.", ephemeral=True)
        return
    await interaction.followup.send(
        f"🔗 В Telegram отправьте `/link {data['code']}`. "
        f"Код действует {int(data['expires_in']) // 60} минут.",
        ephemeral=True,
    )


@client.tree.command(name="unlink_telegram", description="Отвязать Telegram-аккаунт")
async def unlink_telegram(interaction: discord.Interaction) -> None:
    await interaction.response.defer(ephemeral=True)
    await api_post(
        "/integrations/identities/unlink",
        {
            "source_platform": "discord",
            "source_external_id": str(interaction.user.id),
            "target_platform": "telegram",
        },
    )
    await interaction.followup.send("🔓 Telegram-аккаунт отвязан.", ephemeral=True)


@client.tree.command(name="tournament_list", description="Показать доступные турниры")
async def tournament_list(interaction: discord.Interaction) -> None:
    await interaction.response.defer(ephemeral=True)
    tournaments = await api_get("/tournaments")
    embed = discord.Embed(title="🏆 Tournament Hub", colour=discord.Colour.purple())
    if isinstance(tournaments, list) and tournaments:
        for item in tournaments[:10]:
            embed.add_field(
                name=item["name"],
                value=(
                    f"{item['game']} · `{item['format']}` · {item['status']}\n"
                    f"ID: `{item['id']}`"
                ),
                inline=False,
            )
    else:
        embed.description = "Пока нет доступных турниров."
    await interaction.followup.send(embed=embed, ephemeral=True)


@client.tree.command(name="tournament_bracket", description="Показать турнирную сетку")
@app_commands.describe(tournament_id="UUID турнира")
async def tournament_bracket(interaction: discord.Interaction, tournament_id: str) -> None:
    await interaction.response.defer(ephemeral=True)
    if not valid_uuid(tournament_id):
        await interaction.followup.send("❌ Некорректный UUID турнира.", ephemeral=True)
        return
    matches = await api_get(f"/tournaments/{tournament_id}/bracket")
    embed = discord.Embed(title="🧩 Турнирная сетка", colour=discord.Colour.blurple())
    if isinstance(matches, list) and matches:
        for item in matches[:20]:
            embed.add_field(
                name=f"#{item['number']} · {item['bracket_stage']} R{item['round_number']}",
                value=(
                    f"`{short_id(item['participant_a_id'])}` "
                    f"**{item['score_a'] if item['score_a'] is not None else '—'} : "
                    f"{item['score_b'] if item['score_b'] is not None else '—'}** "
                    f"`{short_id(item['participant_b_id'])}`\n{item['status']}"
                ),
                inline=False,
            )
    else:
        embed.description = "Сетка ещё не создана."
    await interaction.followup.send(embed=embed, ephemeral=True)


@client.tree.command(name="tournament_standings", description="Показать таблицу турнира")
@app_commands.describe(tournament_id="UUID турнира")
async def tournament_standings(interaction: discord.Interaction, tournament_id: str) -> None:
    await interaction.response.defer(ephemeral=True)
    if not valid_uuid(tournament_id):
        await interaction.followup.send("❌ Некорректный UUID турнира.", ephemeral=True)
        return
    standings = await api_get(f"/tournaments/{tournament_id}/standings")
    description = ""
    if isinstance(standings, list):
        description = "\n".join(
            f"**{item['position']}. {item['name']}** — {item['points']} очк. "
            f"({item['wins']}-{item['draws']}-{item['losses']})"
            for item in standings[:20]
        )
    await interaction.followup.send(
        embed=discord.Embed(
            title="📊 Турнирная таблица",
            description=description or "Таблица пока пуста.",
            colour=discord.Colour.green(),
        ),
        ephemeral=True,
    )


@client.tree.command(name="rating", description="Показать рейтинг команд")
async def rating(interaction: discord.Interaction) -> None:
    await interaction.response.defer(ephemeral=True)
    teams = await api_get("/leaderboard")
    description = ""
    if isinstance(teams, list):
        description = "\n".join(
            f"**{item['position']}.** {item['name']} — `{item['rating']}`"
            for item in teams[:20]
        )
    await interaction.followup.send(
        embed=discord.Embed(title="📈 Рейтинг", description=description or "Рейтинг пуст."),
        ephemeral=True,
    )


def valid_uuid(value: str) -> bool:
    try:
        UUID(value)
    except ValueError:
        return False
    return True


def short_id(value: str | None) -> str:
    return f"{value[:8]}…" if value else "ожидается"


async def main() -> None:
    if not settings.discord_bot_token:
        raise RuntimeError("DISCORD_BOT_TOKEN is not configured")
    await client.start(settings.discord_bot_token)


if __name__ == "__main__":
    asyncio.run(main())
