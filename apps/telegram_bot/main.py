import asyncio
import logging

import httpx
from aiogram import Bot, Dispatcher, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup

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


@router.message(CommandStart())
async def start(message: Message) -> None:
    await message.answer(
        "🏆 <b>Добро пожаловать в Tournament Hub!</b>\n\n"
        "Создавайте команды, регистрируйтесь на турниры и следите за сеткой.",
        reply_markup=menu,
    )


@router.message(Command("help"))
@router.message(lambda message: message.text == "❓ Помощь")
async def help_command(message: Message) -> None:
    await message.answer(
        "📚 <b>Команды</b>\n"
        "/tournaments — список турниров\n"
        "/matches — мои матчи\n"
        "/rating — таблица рейтинга\n"
        "/profile — профиль"
    )


@router.message(Command("tournaments"))
@router.message(lambda message: message.text == "🏆 Турниры")
async def tournaments(message: Message) -> None:
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(f"{settings.api_base_url}/tournaments")
        response.raise_for_status()
        items = response.json()
    if not items:
        await message.answer("🕊️ Пока нет доступных турниров.")
        return
    text = ["🏆 <b>Турниры</b>"]
    text.extend(f"• {item['name']} — {item['status']}" for item in items[:10])
    await message.answer("\n".join(text))


@router.message(Command("rating"))
@router.message(lambda message: message.text == "📈 Рейтинг")
async def rating(message: Message) -> None:
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(f"{settings.api_base_url}/leaderboard")
        response.raise_for_status()
        items = response.json()
    text = ["📈 <b>Топ команд</b>"]
    text.extend(
        f"{index}. {item['name']} — {item['rating']}"
        for index, item in enumerate(items, 1)
    )
    await message.answer("\n".join(text) if items else "Рейтинг пока пуст.")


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
