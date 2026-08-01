from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from uuid import UUID

import httpx
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandObject, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup, User

from tournament_hub.infrastructure.config import get_settings

settings = get_settings()
router = Router()
menu = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="🏆 Турниры"), KeyboardButton(text="⚔️ Мои матчи")],
        [KeyboardButton(text="👥 Моя команда"), KeyboardButton(text="📈 Рейтинг")],
        [KeyboardButton(text="➕ Создать команду"), KeyboardButton(text="🛠️ Создать турнир")],
        [KeyboardButton(text="👤 Профиль"), KeyboardButton(text="❓ Помощь")],
    ],
    resize_keyboard=True,
)


class TeamWizard(StatesGroup):
    name = State()
    tag = State()
    max_members = State()
    max_substitutes = State()
    confirm = State()


class TournamentWizard(StatesGroup):
    name = State()
    slug = State()
    game = State()
    tournament_format = State()
    max_participants = State()
    confirm = State()


def service_headers() -> dict[str, str]:
    return {"X-Bot-Service-Token": settings.bot_service_token}


async def api_get(path: str) -> object:
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get(f"{settings.api_base_url}{path}")
        response.raise_for_status()
        return response.json()


async def api_post(path: str, payload: Mapping[str, object]) -> object:
    async with httpx.AsyncClient(timeout=15) as client:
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
        "Создавайте команды и турниры пошагово, связывайте Telegram и Discord, "
        "следите за сеткой и уведомлениями.",
        reply_markup=menu,
    )


@router.message(Command("help"))
@router.message(F.text == "❓ Помощь")
async def help_command(message: Message) -> None:
    await message.answer(
        "📚 <b>Команды Tournament Hub v0.4</b>\n"
        "/team_create — мастер создания команды\n"
        "/tournament_create — мастер создания турнира\n"
        "/back — вернуться на шаг назад\n/cancel — отменить текущий мастер\n"
        "/tournaments — список турниров\n"
        "/bracket &lt;ID&gt; — турнирная сетка\n"
        "/standings &lt;ID&gt; — таблица Round Robin\n"
        "/rating — глобальный рейтинг\n"
        "/profile — единый профиль\n"
        "/link discord — получить одноразовый код\n"
        "/link &lt;КОД&gt; — привязать Telegram к Discord\n"
        "/unlink discord — отвязать Discord"
    )


@router.message(Command("back"), StateFilter("*"))
async def back_wizard(message: Message, state: FSMContext) -> None:
    current = await state.get_state()
    previous = {
        TeamWizard.tag.state: (TeamWizard.name, "Введите название команды:"),
        TeamWizard.max_members.state: (TeamWizard.tag, "Введите тег команды:"),
        TeamWizard.max_substitutes.state: (
            TeamWizard.max_members,
            "Введите количество игроков основы:",
        ),
        TeamWizard.confirm.state: (TeamWizard.max_substitutes, "Введите количество запасных:"),
        TournamentWizard.slug.state: (TournamentWizard.name, "Введите название турнира:"),
        TournamentWizard.game.state: (TournamentWizard.slug, "Введите slug турнира:"),
        TournamentWizard.tournament_format.state: (TournamentWizard.game, "Введите игру:"),
        TournamentWizard.max_participants.state: (
            TournamentWizard.tournament_format,
            "Введите single, double или round:",
        ),
        TournamentWizard.confirm.state: (
            TournamentWizard.max_participants,
            "Введите максимальное количество команд:",
        ),
    }
    target = previous.get(current)
    if target is None:
        await message.answer("Это первый шаг. Используйте /cancel для выхода.")
        return
    await state.set_state(target[0])
    await message.answer(f"↩️ {target[1]}")


@router.message(Command("cancel"), StateFilter("*"))
async def cancel_wizard(message: Message, state: FSMContext) -> None:
    current = await state.get_state()
    await state.clear()
    await message.answer(
        "🛑 Мастер отменён." if current else "Активного мастера нет.",
        reply_markup=menu,
    )


@router.message(Command("team_create"))
@router.message(F.text == "➕ Создать команду")
async def team_wizard_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(TeamWizard.name)
    await message.answer("👥 <b>Создание команды</b>\n\nШаг 1/5. Введите название команды:")


@router.message(TeamWizard.name)
async def team_wizard_name(message: Message, state: FSMContext) -> None:
    value = (message.text or "").strip()
    if not 2 <= len(value) <= 100:
        await message.answer("Название должно содержать от 2 до 100 символов.")
        return
    await state.update_data(name=value)
    await state.set_state(TeamWizard.tag)
    await message.answer("Шаг 2/5. Введите тег команды, например <code>NOVA</code>:")


@router.message(TeamWizard.tag)
async def team_wizard_tag(message: Message, state: FSMContext) -> None:
    value = (message.text or "").strip()
    if not 2 <= len(value) <= 12 or not all(char.isalnum() or char in "_-" for char in value):
        await message.answer("Тег: 2–12 символов, только буквы, цифры, _ и -.")
        return
    await state.update_data(tag=value)
    await state.set_state(TeamWizard.max_members)
    await message.answer("Шаг 3/5. Сколько игроков в основном составе? <code>1–20</code>")


@router.message(TeamWizard.max_members)
async def team_wizard_members(message: Message, state: FSMContext) -> None:
    value = parse_int(message.text, 1, 20)
    if value is None:
        await message.answer("Введите целое число от 1 до 20.")
        return
    await state.update_data(max_members=value)
    await state.set_state(TeamWizard.max_substitutes)
    await message.answer("Шаг 4/5. Сколько запасных разрешено? <code>0–10</code>")


@router.message(TeamWizard.max_substitutes)
async def team_wizard_substitutes(message: Message, state: FSMContext) -> None:
    value = parse_int(message.text, 0, 10)
    if value is None:
        await message.answer("Введите целое число от 0 до 10.")
        return
    await state.update_data(max_substitutes=value)
    data = await state.get_data()
    await state.set_state(TeamWizard.confirm)
    await message.answer(
        "Шаг 5/5. Проверьте данные:\n\n"
        f"Название: <b>{data['name']}</b>\n"
        f"Тег: <code>{data['tag']}</code>\n"
        f"Основа: {data['max_members']}\n"
        f"Запасные: {value}\n\n"
        "Отправьте <b>да</b> для создания или /cancel."
    )


@router.message(TeamWizard.confirm)
async def team_wizard_confirm(message: Message, state: FSMContext) -> None:
    if (message.text or "").strip().lower() not in {"да", "yes", "создать"}:
        await message.answer("Отправьте <b>да</b> или /cancel.")
        return
    if message.from_user is None:
        return
    data = await state.get_data()
    try:
        result = await api_post(
            "/integrations/wizards/teams",
            identity_payload(message.from_user) | data,
        )
    except httpx.HTTPStatusError as exc:
        await message.answer(f"❌ Не удалось создать команду: HTTP {exc.response.status_code}")
        return
    if not isinstance(result, dict):
        await message.answer("❌ API вернул некорректный ответ.")
        return
    await state.clear()
    await message.answer(
        f"✅ Команда <b>{result['name']} [{result['tag']}]</b> создана.\n"
        f"ID: <code>{result['id']}</code>",
        reply_markup=menu,
    )


@router.message(Command("tournament_create"))
@router.message(F.text == "🛠️ Создать турнир")
async def tournament_wizard_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(TournamentWizard.name)
    await message.answer(
        "🏟️ <b>Создание турнира</b>\n\n"
        "Доступно пользователям с ролью organizer.\n"
        "Шаг 1/6. Введите название турнира:"
    )


@router.message(TournamentWizard.name)
async def tournament_wizard_name(message: Message, state: FSMContext) -> None:
    value = (message.text or "").strip()
    if not 3 <= len(value) <= 160:
        await message.answer("Название должно содержать от 3 до 160 символов.")
        return
    await state.update_data(name=value)
    await state.set_state(TournamentWizard.slug)
    await message.answer("Шаг 2/6. Введите slug: <code>weekend-cup</code>")


@router.message(TournamentWizard.slug)
async def tournament_wizard_slug(message: Message, state: FSMContext) -> None:
    value = (message.text or "").strip().lower()
    if not value or value.strip("abcdefghijklmnopqrstuvwxyz0123456789-"):
        await message.answer("Slug должен содержать строчные латинские буквы, цифры и дефисы.")
        return
    if value.startswith("-") or value.endswith("-") or "--" in value:
        await message.answer("Slug не должен начинаться/заканчиваться дефисом или содержать --.")
        return
    await state.update_data(slug=value)
    await state.set_state(TournamentWizard.game)
    await message.answer("Шаг 3/6. Укажите игру:")


@router.message(TournamentWizard.game)
async def tournament_wizard_game(message: Message, state: FSMContext) -> None:
    value = (message.text or "").strip()
    if not 2 <= len(value) <= 80:
        await message.answer("Название игры должно содержать от 2 до 80 символов.")
        return
    await state.update_data(game=value)
    await state.set_state(TournamentWizard.tournament_format)
    await message.answer(
        "Шаг 4/6. Выберите формат:\n"
        "<code>single</code> — Single Elimination\n"
        "<code>double</code> — Double Elimination\n"
        "<code>round</code> — Round Robin"
    )


@router.message(TournamentWizard.tournament_format)
async def tournament_wizard_format(message: Message, state: FSMContext) -> None:
    formats = {
        "single": "single_elimination",
        "double": "double_elimination",
        "round": "round_robin",
    }
    value = formats.get((message.text or "").strip().lower())
    if value is None:
        await message.answer(
            "Введите <code>single</code>, <code>double</code> или <code>round</code>."
        )
        return
    await state.update_data(format=value)
    await state.set_state(TournamentWizard.max_participants)
    await message.answer("Шаг 5/6. Максимальное количество команд: <code>2–1024</code>")


@router.message(TournamentWizard.max_participants)
async def tournament_wizard_limit(message: Message, state: FSMContext) -> None:
    value = parse_int(message.text, 2, 1024)
    if value is None:
        await message.answer("Введите целое число от 2 до 1024.")
        return
    await state.update_data(
        max_participants=value,
        description="Создан через Telegram FSM Tournament Hub",
    )
    data = await state.get_data()
    await state.set_state(TournamentWizard.confirm)
    await message.answer(
        "Шаг 6/6. Проверьте данные:\n\n"
        f"Название: <b>{data['name']}</b>\n"
        f"Slug: <code>{data['slug']}</code>\n"
        f"Игра: {data['game']}\n"
        f"Формат: <code>{data['format']}</code>\n"
        f"Лимит: {value}\n\n"
        "Отправьте <b>да</b> для создания или /cancel."
    )


@router.message(TournamentWizard.confirm)
async def tournament_wizard_confirm(message: Message, state: FSMContext) -> None:
    if (message.text or "").strip().lower() not in {"да", "yes", "создать"}:
        await message.answer("Отправьте <b>да</b> или /cancel.")
        return
    if message.from_user is None:
        return
    data = await state.get_data()
    try:
        result = await api_post(
            "/integrations/wizards/tournaments",
            identity_payload(message.from_user) | data,
        )
    except httpx.HTTPStatusError as exc:
        detail = exc.response.json().get("detail", "unknown error") if exc.response.content else ""
        await message.answer(
            f"❌ Не удалось создать турнир: {detail} (HTTP {exc.response.status_code})"
        )
        return
    if not isinstance(result, dict):
        await message.answer("❌ API вернул некорректный ответ.")
        return
    await state.clear()
    await message.answer(
        f"✅ Турнир <b>{result['name']}</b> создан.\nID: <code>{result['id']}</code>",
        reply_markup=menu,
    )


@router.message(Command("profile"))
@router.message(F.text == "👤 Профиль")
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
        data = await api_post(
            "/integrations/link-codes/confirm",
            {
                "code": argument,
                "platform": "telegram",
                "external_id": str(message.from_user.id),
                "username": message.from_user.username,
            },
        )
        if isinstance(data, dict):
            await message.answer("✅ Telegram успешно привязан к единому аккаунту.")
        return
    if argument.lower() != "discord":
        await message.answer(
            "Использование: <code>/link discord</code> или <code>/link КОД</code>."
        )
        return
    data = await api_post(
        "/integrations/link-codes",
        identity_payload(message.from_user) | {"target_platform": "discord"},
    )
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
@router.message(F.text == "🏆 Турниры")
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
@router.message(F.text == "📈 Рейтинг")
async def rating(message: Message) -> None:
    items = await api_get("/leaderboard")
    if not isinstance(items, list):
        items = []
    text = ["📈 <b>Топ команд</b>"]
    text.extend(f"{item['position']}. {item['name']} — {item['rating']}" for item in items[:20])
    await message.answer("\n".join(text) if items else "Рейтинг пока пуст.")


def parse_int(value: str | None, minimum: int, maximum: int) -> int | None:
    try:
        result = int((value or "").strip())
    except ValueError:
        return None
    return result if minimum <= result <= maximum else None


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
    storage = RedisStorage.from_url(
        settings.redis_url,
        state_ttl=1200,
        data_ttl=1200,
    )
    dispatcher = Dispatcher(storage=storage)
    dispatcher.include_router(router)
    await dispatcher.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
