from pathlib import Path


def replace(path: str, old: str, new: str) -> None:
    file = Path(path)
    text = file.read_text()
    if old not in text:
        raise SystemExit(f"Expected fragment not found in {path}: {old!r}")
    file.write_text(text.replace(old, new))


path = "apps/discord_bot/main.py"
replace(
    path,
    '    name: discord.ui.TextInput[Any] = discord.ui.TextInput(label="Название", min_length=2, max_length=100)\n',
    '    name: discord.ui.TextInput[Any] = discord.ui.TextInput(\n'
    '        label="Название", min_length=2, max_length=100\n'
    '    )\n',
)
replace(
    path,
    '    max_members: discord.ui.TextInput[Any] = discord.ui.TextInput(label="Игроков в основе", default="5", max_length=2)\n',
    '    max_members: discord.ui.TextInput[Any] = discord.ui.TextInput(\n'
    '        label="Игроков в основе", default="5", max_length=2\n'
    '    )\n',
)
replace(
    path,
    '    max_substitutes: discord.ui.TextInput[Any] = discord.ui.TextInput(label="Запасных", default="2", max_length=2)\n',
    '    max_substitutes: discord.ui.TextInput[Any] = discord.ui.TextInput(\n'
    '        label="Запасных", default="2", max_length=2\n'
    '    )\n',
)
replace(
    path,
    '    name: discord.ui.TextInput[Any] = discord.ui.TextInput(label="Название", min_length=3, max_length=160)\n',
    '    name: discord.ui.TextInput[Any] = discord.ui.TextInput(\n'
    '        label="Название", min_length=3, max_length=160\n'
    '    )\n',
)
replace(
    path,
    '    slug: discord.ui.TextInput[Any] = discord.ui.TextInput(label="Slug", placeholder="weekend-cup", max_length=180)\n',
    '    slug: discord.ui.TextInput[Any] = discord.ui.TextInput(\n'
    '        label="Slug", placeholder="weekend-cup", max_length=180\n'
    '    )\n',
)
replace(
    path,
    '    game: discord.ui.TextInput[Any] = discord.ui.TextInput(label="Игра", min_length=2, max_length=80)\n',
    '    game: discord.ui.TextInput[Any] = discord.ui.TextInput(\n'
    '        label="Игра", min_length=2, max_length=80\n'
    '    )\n',
)
replace(
    path,
    '    max_participants: discord.ui.TextInput[Any] = discord.ui.TextInput(label="Максимум команд", default="16", max_length=4)\n',
    '    max_participants: discord.ui.TextInput[Any] = discord.ui.TextInput(\n'
    '        label="Максимум команд", default="16", max_length=4\n'
    '    )\n',
)

replace(
    "src/tournament_hub/infrastructure/delivery.py",
    "import smtplib\nfrom email.message import EmailMessage\nfrom typing import Any, Awaitable, cast\n",
    "import smtplib\nfrom collections.abc import Awaitable\nfrom email.message import EmailMessage\nfrom typing import Any, cast\n",
)
