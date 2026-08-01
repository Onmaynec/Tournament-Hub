import asyncio
import logging
from collections.abc import Mapping
from uuid import UUID

import httpx
from aiogram import Bot, Dispatcher, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup, User

from tournament_hub.infrastructure.config import get_settings

settings = get_settings()
router = Router()
menu = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="🏆 Турниры"), KeyboardButton(text="⚔️ Мои матчи")],
        [KeyboardButton(text="👥 Моя команда"), KeyboardButton(text="📈 Рейтинг")],
        [KeyboardButton(text="👤 Профиль"), KeyboardButton(text="❓ Помощь")],
    ],
    resize_keyboard=True,
)


def service_headers() -> dict[str, str]:
    return {"X-Bot-Service-Token": settings.bot_service_token}


async def api_get(path: str) -> object:
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(f"{settings.api_base_url}{path}")
        response.raise_for_status()
        return response.json()


async def api_post(path: str, payload: Mapping[str, object]) -> object:
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.post(
            f"{settings.api_base_url}{path}",
            json=payload,
            headers=service_headers(),
        )
        response.raise_for_status()
        return response.json() if response.content else {}


def identity_payload(user: User) -> dict[str, object]:
    return {
        "platform": "telegram",
        "external_id": str(user.id),
        "username": user.username,
        "display_name": user.full_name,
    }


@router.message(CommandStart())
async def start(message: Message) -> None:
    await message.answer(
        "🏆 <b>Добро пожаловать в Tournament Hub!</b>\n\n"
        "Создавайте команды, связывайте Telegram и Discord и следите за сеткой.",
        reply_markup=menu,
    )


@router.message(Command("help"))
@router.message(lambda message: message.text == "❓ Помощь")
async def help_command(message: Message) -> None:
    await message.answer(
        "📚 <b>Команды Tournament Hub v0.3</b>\n"
        "/tournaments — список турниров\n"
        "/bracket &lt;ID&gt; — турнирная сетка\n"
        "/standings &lt;ID&gt; — таблица Round Robin\n"
        "/rating — глобальный рейтинг\n"
        "/profile — единый профиль\n"
        "/link discord — получить одноразовый код\n"
        "/link &lt;КОД&gt; — привязать Telegram к Discord\n"
        "/unlink discord — отвязать Discord"
    )


@router.message(Command("profile"))
@router.message(lambda message: message.text == "👤 Профиль")
async def profile(message: Message) -> None:
    if message.from_user is None:
        return
    data = await api_post("/integrations/identities/ensure", identity_payload(message.from_user))
    if not isinstance(data, dict):
        await message.answer("Не удалось загрузить профиль.")
        return
    await message.answer(
        "👤 <b>Единый профиль</b>\n"
        f"Имя: <b>{data['display_name']}</b>\n"
        f"Рейтинг: <b>{data['rating']}</b>\n"
        f"UUID: <code>{data['id']}</code>"
    )


@router.message(Command("link"))
async def link_account(message: Message, command: CommandObject) -> None:
    if message.from_user is None:
        return
    argument = (command.args or "discord").strip()
    if len(argument.replace("-", "")) == 8 and argument.lower() != "discord":
        confirm_payload = {
            "code": argument,
            "platform": "telegram",
            "external_id": str(message.from_user.id),
            "username": message.from_user.username,
        }
        data = await api_post("/integrations/link-codes/confirm", confirm_payload)
        if isinstance(data, dict):
            await message.answer("✅ Telegram успешно привязан к единому аккаунту.")
        return
    if argument.lower() != "discord":
        await message.answer(
            "Поддерживается: <code>/link discord</code> или <code>/link КОД</code>."
        )
        return
    issue_payload = identity_payload(message.from_user) | {"target_platform": "discord"}
    data = await api_post("/integrations/link-codes", issue_payload)
    if not isinstance(data, dict):
        await message.answer("Не удалось создать код привязки.")
        return
    await message.answer(
        "🔗 <b>Код привязки Discord</b>\n\n"
        f"В Discord выполните <code>/link {data['code']}</code>.\n"
        f"Код действует {int(data['expires_in']) // 60} минут и используется один раз."
    )


@router.message(Command("unlink"))
async def unlink_account(message: Message, command: CommandObject) -> None:
    if message.from_user is None:
        return
    target = (command.args or "discord").strip().lower()
    if target != "discord":
        await message.answer("Использование: <code>/unlink discord</code>")
        return
    await api_post(
        "/integrations/identities/unlink",
        {
            "source_platform": "telegram",
            "source_external_id": str(message.from_user.id),
            "target_platform": "discord",
        },
    )
    await message.answer("🔓 Discord-аккаунт отвязан.")


@router.message(Command("tournaments"))
@router.message(lambda message: message.text == "🏆 Турниры")
async def tournaments(message: Message) -> None:
    items = await api_get("/tournaments")
    if not isinstance(items, list) or not items:
        await message.answer("🕊️ Пока нет доступных турниров.")
        return
    text = ["🏆 <b>Турниры</b>"]
    text.extend(
        f"• <b>{item['name']}</b> — {item['format']} / {item['status']}\n"
        f"  <code>{item['id']}</code>"
        for item in items[:10]
    )
    await message.answer("\n".join(text))


@router.message(Command("bracket"))
async def bracket(message: Message, command: CommandObject) -> None:
    tournament_id = parse_uuid(command.args)
    if tournament_id is None:
        await message.answer("Использование: <code>/bracket ID_ТУРНИРА</code>")
        return
    matches = await api_get(f"/tournaments/{tournament_id}/bracket")
    if not isinstance(matches, list) or not matches:
        await message.answer("🧩 Сетка ещё не создана.")
        return
    lines = ["🧩 <b>Турнирная сетка</b>"]
    for item in matches[:25]:
        lines.append(
            f"#{item['number']} · {item['bracket_stage']} R{item['round_number']}\n"
            f"<code>{short_id(item['participant_a_id'])}</code> "
            f"{item['score_a'] if item['score_a'] is not None else '—'} : "
            f"{item['score_b'] if item['score_b'] is not None else '—'} "
            f"<code>{short_id(item['participant_b_id'])}</code>"
        )
    await message.answer("\n".join(lines))


@router.message(Command("standings"))
async def standings(message: Message, command: CommandObject) -> None:
    tournament_id = parse_uuid(command.args)
    if tournament_id is None:
        await message.answer("Использование: <code>/standings ID_ТУРНИРА</code>")
        return
    items = await api_get(f"/tournaments/{tournament_id}/standings")
    if not isinstance(items, list) or not items:
        await message.answer("📊 Таблица пока пуста.")
        return
    lines = ["📊 <b>Турнирная таблица</b>"]
    lines.extend(
        f"{item['position']}. <b>{item['name']}</b> — {item['points']} очк. "
        f"({item['wins']}-{item['draws']}-{item['losses']})"
        for item in items[:20]
    )
    await message.answer("\n".join(lines))


@router.message(Command("rating"))
@router.message(lambda message: message.text == "📈 Рейтинг")
async def rating(message: Message) -> None:
    items = await api_get("/leaderboard")
    if not isinstance(items, list):
        items = []
    text = ["📈 <b>Топ команд</b>"]
    text.extend(f"{item['position']}. {item['name']} — {item['rating']}" for item in items[:20])
    await message.answer("\n".join(text) if items else "Рейтинг пока пуст.")


def parse_uuid(value: str | None) -> UUID | None:
    if not value:
        return None
    try:
        return UUID(value.strip())
    except ValueError:
        return None


def short_id(value: str | None) -> str:
    return f"{value[:8]}…" if value else "ожидается"


async def main() -> None:
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured")
    logging.basicConfig(level=settings.log_level)
    bot = Bot(settings.telegram_bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dispatcher = Dispatcher()
    dispatcher.include_router(router)
    await dispatcher.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
