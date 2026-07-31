import asyncio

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


@client.event
async def on_ready() -> None:
    print(f"Tournament Hub Discord bot connected as {client.user}")


@client.tree.command(name="tournament_list", description="Показать доступные турниры")
async def tournament_list(interaction: discord.Interaction) -> None:
    await interaction.response.defer(ephemeral=True)
    async with httpx.AsyncClient(timeout=10) as http:
        response = await http.get(f"{settings.api_base_url}/tournaments")
        response.raise_for_status()
        tournaments = response.json()
    embed = discord.Embed(title="🏆 Tournament Hub", colour=discord.Colour.purple())
    if tournaments:
        for item in tournaments[:10]:
            embed.add_field(
                name=item["name"],
                value=f"{item['game']} · {item['status']}",
                inline=False,
            )
    else:
        embed.description = "Пока нет доступных турниров."
    await interaction.followup.send(embed=embed, ephemeral=True)


@client.tree.command(name="rating", description="Показать рейтинг команд")
async def rating(interaction: discord.Interaction) -> None:
    await interaction.response.defer(ephemeral=True)
    async with httpx.AsyncClient(timeout=10) as http:
        response = await http.get(f"{settings.api_base_url}/leaderboard")
        response.raise_for_status()
        teams = response.json()
    description = "\n".join(
        f"**{index}.** {item['name']} — `{item['rating']}`" for index, item in enumerate(teams, 1)
    )
    await interaction.followup.send(
        embed=discord.Embed(title="📈 Рейтинг", description=description or "Рейтинг пуст."),
        ephemeral=True,
    )


async def main() -> None:
    if not settings.discord_bot_token:
        raise RuntimeError("DISCORD_BOT_TOKEN is not configured")
    await client.start(settings.discord_bot_token)


if __name__ == "__main__":
    asyncio.run(main())
