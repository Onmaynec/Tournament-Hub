import asyncio
from uuid import UUID

import discord
import httpx
from discord import app_commands

from tournament_hub.infrastructure.config import get_settings

settings = get_settings()


class TournamentClient(discord.Client):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self) -> None:
        await self.tree.sync()


client = TournamentClient()


async def api_get(path: str) -> object:
    async with httpx.AsyncClient(timeout=10) as http:
        response = await http.get(f"{settings.api_base_url}{path}")
        response.raise_for_status()
        return response.json()


@client.event
async def on_ready() -> None:
    print(f"Tournament Hub Discord bot connected as {client.user}")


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
