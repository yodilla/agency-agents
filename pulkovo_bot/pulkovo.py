import re
import aiohttp

API_BASE = "https://pulkovoairport.ru/api/"
TIMEOUT = aiohttp.ClientTimeout(total=10)

AIRCRAFT_MAP = {
    "73H": "Boeing 737-800",
    "B738": "Boeing 737-800",
    "SU9": "Sukhoi Superjet 100",
    "SU95": "Sukhoi Superjet 100",
    "320": "Airbus A320",
    "32A": "Airbus A320",
    "A320": "Airbus A320",
    "321": "Airbus A321",
    "A321": "Airbus A321",
    "319": "Airbus A319",
    "A319": "Airbus A319",
    "333": "Airbus A330-300",
    "A333": "Airbus A330-300",
    "7M8": "Boeing 737 MAX 8",
    "B38M": "Boeing 737 MAX 8",
}

STATUS_EMOJI = {
    "SKD": "🟢",
    "DLY": "🔴",
    "DEP": "✈️",
    "CAN": "❌",
    "BRD": "🚪",
    "GCL": "🔒",
}


def safe_str(val) -> str:
    return val if isinstance(val, str) else ""


def normalize_flight(raw: str) -> str:
    raw = raw.strip().upper()
    m = re.match(r"^([A-Z0-9]{2})\s*(\d{1,4}[A-Z]?)$", raw)
    if m:
        return f"{m.group(1)} {m.group(2)}"
    return raw


def fmt_time(iso: str) -> str:
    if not iso:
        return ""
    try:
        return iso[11:16]
    except Exception:
        return ""


def aircraft_name(code: str) -> str:
    return AIRCRAFT_MAP.get(code, code)


def format_flight(f: dict, flight_type: str = "departure") -> str:
    status_code = safe_str(f.get("OD_RFS_CODE"))
    emoji = STATUS_EMOJI.get(status_code, "🟢")

    if flight_type == "departure":
        dest = safe_str(f.get("OD_RAP_DESTINATION_NAME_RU")) or safe_str(f.get("OD_RAP_DESTINATION_NAME_EN"))
    else:
        dest = safe_str(f.get("OD_RAP_DESTINATION_NAME_RU")) or safe_str(f.get("OD_RAP_DESTINATION_NAME_EN"))

    flight_num = safe_str(f.get("OD_FLIGHT_NUMBER"))
    airline = safe_str(f.get("OD_RAL_NAME_RUS")) or safe_str(f.get("OD_RAL_NAME_EN"))

    codeshare = safe_str(f.get("OD_FLIGHT_NUMBER_K1"))
    codeshare_airline = safe_str(f.get("OD_RAL_NAME_RUS_K1"))

    std = fmt_time(safe_str(f.get("OD_STD")))
    etd = fmt_time(safe_str(f.get("OD_ETD")))
    status_text = safe_str(f.get("OD_STATUS_RU"))

    terminal = safe_str(f.get("OD_RTRM_CODE"))
    counters = safe_str(f.get("OD_COUNTERS"))
    gates = safe_str(f.get("OD_GATES"))
    board_begin = fmt_time(safe_str(f.get("OD_BOARDING_BEGIN_PLAN")))
    board_end = fmt_time(safe_str(f.get("OD_BOARDING_END_PLAN")))
    counter_begin = fmt_time(safe_str(f.get("OD_COUNTER_BEGIN_PLAN")))
    counter_end = fmt_time(safe_str(f.get("OD_COUNTER_END_PLAN")))

    aircraft_code = safe_str(f.get("OD_RACT_CODE")) or safe_str(f.get("OD_RACT_ICAO_CODE"))
    board_num = safe_str(f.get("OD_RAC_CODE"))
    pax = safe_str(f.get("OD_PAX_TOTAL"))
    rct = safe_str(f.get("OD_RCT_CODE"))

    lines = [f"{emoji} {flight_num} — {dest}", f"✈️ {airline}"]

    if codeshare:
        cs_info = f"🔁 Код-шеринг: {codeshare}"
        if codeshare_airline:
            cs_info += f" ({codeshare_airline})"
        lines.append(cs_info)

    lines.append("")

    if status_code == "DLY" and etd and etd != std:
        lines.append(f"⏰ Вылет: {etd} (план: {std}) — {status_text or 'Задержан'}")
    elif status_text:
        lines.append(f"⏰ Вылет: {std} — {status_text}")
    else:
        lines.append(f"⏰ Вылет по расписанию: {std}")

    if counter_begin and counter_end:
        lines.append(f"📋 Регистрация: {counter_begin} – {counter_end}")

    lines.append("")

    if terminal:
        lines.append(f"🏢 Терминал: {terminal}")
    if counters:
        lines.append(f"🎫 Стойки регистрации: {counters}")
    if gates:
        lines.append(f"🚪 Выход на посадку: {gates}")
    if board_begin and board_end:
        lines.append(f"🕐 Посадка: {board_begin} – {board_end}")

    lines.append("")

    if aircraft_code:
        name = aircraft_name(aircraft_code)
        lines.append(f"🛩 Самолёт: {name}")
    if board_num:
        lines.append(f"🔢 Борт: {board_num}")
    if pax:
        lines.append(f"👥 Пассажиров: {pax}")

    if rct == "I":
        lines.append("🌍 Международный рейс")
    elif rct == "D":
        lines.append("🏠 Внутренний рейс")

    return "\n".join(lines)


async def fetch_flights(flight_type: str, when: int) -> list[dict]:
    url = f"{API_BASE}?type={flight_type}&when={when}"
    async with aiohttp.ClientSession(timeout=TIMEOUT) as session:
        async with session.get(url) as resp:
            resp.raise_for_status()
            data = await resp.json(content_type=None)
            if isinstance(data, list):
                return data
            return data.get("flights", []) if isinstance(data, dict) else []


async def find_flight(flight_number: str) -> tuple[dict | None, str]:
    """Returns (flight_dict, flight_type) or (None, '')."""
    norm = normalize_flight(flight_number)
    for when in (0, 1):
        for ftype in ("departure", "arrival"):
            try:
                flights = await fetch_flights(ftype, when)
            except Exception:
                continue
            for f in flights:
                fn = normalize_flight(safe_str(f.get("OD_FLIGHT_NUMBER")))
                fn_k1 = normalize_flight(safe_str(f.get("OD_FLIGHT_NUMBER_K1")))
                if fn == norm or fn_k1 == norm:
                    return f, ftype
    return None, ""
