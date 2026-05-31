import asyncio
import logging
import os
import re

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from pulkovo import find_flight, normalize_flight, format_flight, safe_str
from scheduler import subscriptions, check_subscriptions

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ["BOT_TOKEN"]

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

FLIGHT_RE = re.compile(r"^[A-Za-z0-9]{2}\s?\d{1,4}[A-Za-z]?$")


@dp.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer(
        "👋 Привет! Я бот для отслеживания рейсов аэропорта Пулково (LED).\n\n"
        "Просто напишите номер рейса (например, <code>SU 1234</code>) — и я покажу актуальную информацию.\n\n"
        "Команды:\n"
        "/flight SU1234 — информация о рейсе\n"
        "/track SU1234 — подписаться на уведомления\n"
        "/untrack SU1234 — отписаться\n"
        "/mytracks — мои подписки\n"
        "/help — справка",
        parse_mode="HTML",
    )


@dp.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "ℹ️ <b>Справка</b>\n\n"
        "Отправьте номер рейса в любом формате: <code>SU1234</code>, <code>su 1234</code>, <code>FV6587</code>.\n\n"
        "<b>Команды:</b>\n"
        "/flight &lt;номер&gt; — информация о рейсе\n"
        "/track &lt;номер&gt; — уведомлять при изменении статуса\n"
        "/untrack &lt;номер&gt; — отписаться от рейса\n"
        "/mytracks — список ваших подписок\n\n"
        "Рейсы ищутся среди вылетов и прилётов на сегодня и завтра.",
        parse_mode="HTML",
    )


async def show_flight(message: Message, flight_number: str) -> None:
    norm = normalize_flight(flight_number)
    await message.answer(f"🔍 Ищу рейс {norm}…")
    try:
        flight, ftype = await find_flight(norm)
    except Exception:
        await message.answer("⚠️ Не удалось получить данные от API Пулково. Попробуйте позже.")
        return
    if flight is None:
        await message.answer(f"❌ Рейс {norm} не найден среди вылетов и прилётов на сегодня/завтра.")
        return
    await message.answer(format_flight(flight, ftype))


@dp.message(Command("flight"))
async def cmd_flight(message: Message) -> None:
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        await message.answer("Укажите номер рейса: /flight SU1234")
        return
    await show_flight(message, parts[1].strip())


@dp.message(Command("track"))
async def cmd_track(message: Message) -> None:
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        await message.answer("Укажите номер рейса: /track SU1234")
        return
    norm = normalize_flight(parts[1].strip())
    chat_id = message.chat.id

    try:
        flight, _ = await find_flight(norm)
    except Exception:
        await message.answer("⚠️ Не удалось получить данные от API Пулково. Попробуйте позже.")
        return
    if flight is None:
        await message.answer(f"❌ Рейс {norm} не найден — подписка невозможна.")
        return

    status = safe_str(flight.get("OD_RFS_CODE"))
    if chat_id not in subscriptions:
        subscriptions[chat_id] = {}
    subscriptions[chat_id][norm] = status
    await message.answer(f"✅ Подписка оформлена на рейс {norm}. Я сообщу при изменении статуса.")


@dp.message(Command("untrack"))
async def cmd_untrack(message: Message) -> None:
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        await message.answer("Укажите номер рейса: /untrack SU1234")
        return
    norm = normalize_flight(parts[1].strip())
    chat_id = message.chat.id
    if chat_id in subscriptions and norm in subscriptions[chat_id]:
        del subscriptions[chat_id][norm]
        await message.answer(f"🗑 Подписка на рейс {norm} удалена.")
    else:
        await message.answer(f"У вас нет подписки на рейс {norm}.")


@dp.message(Command("mytracks"))
async def cmd_mytracks(message: Message) -> None:
    chat_id = message.chat.id
    tracks = subscriptions.get(chat_id, {})
    if not tracks:
        await message.answer("У вас нет активных подписок.")
        return
    lines = ["📋 <b>Ваши подписки:</b>"]
    for fn in tracks:
        lines.append(f"• {fn}")
    await message.answer("\n".join(lines), parse_mode="HTML")


@dp.message(F.text.regexp(FLIGHT_RE))
async def free_input_flight(message: Message) -> None:
    await show_flight(message, message.text.strip())


async def main() -> None:
    asyncio.create_task(check_subscriptions(bot))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
