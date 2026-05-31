import asyncio
import logging
from pulkovo import find_flight, safe_str, STATUS_EMOJI, format_flight

logger = logging.getLogger(__name__)

# {chat_id: {normalized_flight_number: last_status_code}}
subscriptions: dict[int, dict[str, str]] = {}

STATUS_LABEL = {
    "SKD": "По расписанию",
    "DLY": "Задержан",
    "DEP": "Вылетел",
    "CAN": "Отменён",
    "BRD": "Идёт посадка",
    "GCL": "Выход закрыт",
}


async def check_subscriptions(bot) -> None:
    while True:
        await asyncio.sleep(60)
        if not subscriptions:
            continue
        for chat_id, flights in list(subscriptions.items()):
            for flight_num, last_status in list(flights.items()):
                try:
                    flight, ftype = await find_flight(flight_num)
                    if flight is None:
                        continue
                    new_status = safe_str(flight.get("OD_RFS_CODE"))
                    if new_status and new_status != last_status:
                        subscriptions[chat_id][flight_num] = new_status
                        emoji = STATUS_EMOJI.get(new_status, "ℹ️")
                        label = STATUS_LABEL.get(new_status, new_status)
                        await bot.send_message(
                            chat_id,
                            f"🔔 Обновление по рейсу {flight_num}:\n"
                            f"{emoji} Новый статус: {label}\n\n"
                            + format_flight(flight, ftype),
                        )
                except Exception as e:
                    logger.warning("Ошибка при проверке %s: %s", flight_num, e)
