"""Read the states of an integration and put values into spoken German."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
import math
import re

from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util

MISSING = {"", "unknown", "unavailable"}
# Keys that integrations and Home Assistant use internally, e.g. "dhi:" and 32 hexadecimal digits; nobody wants to hear them.
INTERNAL_KEY = re.compile(r"(?<![\w-])(?:[a-z]{2,10}:)?(?:[0-9a-f]{24,}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})(?![\w-])",
                          re.IGNORECASE)
MAX_FACTS = 120
MAX_TEXT = 80
WEEKDAYS = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
# Unit -> singular and plural
UNITS = {"min": ("Minute", "Minuten"), "h": ("Stunde", "Stunden"), "d": ("Tag", "Tage"), "%": ("Prozent",) * 2,
         "°C": ("Grad",) * 2, "kg": ("Kilogramm",) * 2, "g": ("Gramm",) * 2, "L": ("Liter",) * 2, "l": ("Liter",) * 2,
         "ml": ("Milliliter",) * 2, "mL": ("Milliliter",) * 2, "W": ("Watt",) * 2, "kWh": ("Kilowattstunden",) * 2,
         "pcs": ("Stück",) * 2, "Stk.": ("Stück",) * 2, "Stk": ("Stück",) * 2, "m": ("Meter",) * 2, "km": ("Kilometer",) * 2,
         "bpm": ("Schläge pro Minute",) * 2, "Pkt.": ("Punkt", "Punkte"), "ms": ("Millisekunden",) * 2,
         "steps": ("Schritt", "Schritte"), "kcal": ("Kilokalorien",) * 2,
         "kW": ("Kilowatt",) * 2, "Wh": ("Wattstunden",) * 2, "V": ("Volt",) * 2, "A": ("Ampere",) * 2}
LARGER = {"g": "kg", "ml": "L", "mL": "L", "m": "km"}      # from 1000 on
SMALLER = {"kW": "W"}                                      # below 1


@dataclass(frozen=True)
class Value:
    key: str        # stable key given by the integration
    device: str     # name of the room, the child or the device
    device_id: str
    state: State


def installed(hass: HomeAssistant, domain: str) -> bool:
    return any(entry.state.value == "loaded" for entry in hass.config_entries.async_entries(domain))


def stable_key(entity: er.RegistryEntry) -> str:
    """Independent of the language and of changed entity IDs."""
    if entity.translation_key:
        return entity.translation_key
    return entity.unique_id.removeprefix(f"{entity.config_entry_id}_").removeprefix("network_")


def values(hass: HomeAssistant, platform: str, keys) -> list[Value]:
    """Known states of the listed keys, sorted by device and in the order of the keys."""
    devices, order, found = dr.async_get(hass), {key: i for i, key in enumerate(keys)}, []
    for entity in er.async_get(hass).entities.values():
        if (entity.platform != platform or entity.domain not in {"sensor", "binary_sensor"} or entity.disabled_by
                or (key := stable_key(entity)) not in order):
            continue
        state = hass.states.get(entity.entity_id)
        if state is None or state.state in MISSING:
            continue
        device = devices.async_get(entity.device_id) if entity.device_id else None
        found.append(Value(key, (device.name_by_user or device.name or "") if device else "",
                           entity.device_id or "", state))
    return sorted(found, key=lambda value: (value.device.casefold(), order[value.key], value.state.entity_id))


def by_device(found: list[Value]) -> dict[str, dict[str, State]]:
    """Device ID -> key -> state."""
    result: dict[str, dict[str, State]] = {}
    for value in found:
        result.setdefault(value.device_id, {})[value.key] = value.state
    return result


def plain(text: object, length: int = MAX_TEXT) -> str:
    """Names can come from outside, e.g. from a device in the Wi-Fi; keep only harmless characters."""
    return re.sub(r"[^\w .,:;%°/&()+'–-]+", " ", without_keys(str(text))).strip()[:length].strip()


def without_keys(text: str) -> str:
    """A text without internal keys."""
    if not INTERNAL_KEY.search(text):
        return text
    return re.sub(r"\s+(?=[.,;:!?]|$)", "", re.sub(r" {2,}", " ", INTERNAL_KEY.sub("", text)))


def facts(found: list[Value], about: str | None = None) -> list[dict]:
    """Names and values for the language model, limited to what was asked if that is known."""
    rows = [{"name": plain(value.state.name), "value": readable(value.state)} for value in found]
    wanted = words(about)
    chosen = [row for row in rows if all(word in row["name"].casefold() for word in wanted)]
    return (chosen or rows)[:MAX_FACTS]


def words(text: str | None) -> list[str]:
    return re.findall(r"[\w-]+", (text or "").casefold())


def same_name(spoken: str, name: str | None) -> bool:
    """A room or person is meant by its full name or, for persons, by the first name."""
    spoken_words, known = words(spoken), words(name)
    return bool(known) and (spoken_words == known or spoken_words == known[:1])


def readable(state: State) -> str:
    if state.domain == "binary_sensor":
        return "ja" if state.state == "on" else "nein"
    kind = state.attributes.get("device_class")
    if kind == "timestamp" and (stamp := dt_util.parse_datetime(state.state)):
        return moment(stamp)
    if kind == "date" and (day := dt_util.parse_date(state.state)):
        return spoken_day(day)
    unit = state.attributes.get("unit_of_measurement")
    return amount(state.state, unit) if number(state.state) is not None else plain(state.state)


def number(value: object) -> float | None:
    try:
        result = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def spoken_number(value: float, digits: int = 1) -> str:
    text = f"{value:.{digits}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text == "-0" else text.replace(".", ",")


def amount(value: object, unit: str | None, digits: int = 1) -> str:
    """For example 2.500 and kg become "2,5 Kilogramm"."""
    size = number(value) or 0.0
    if unit in LARGER and abs(size) >= 1000:
        size, unit = size / 1000, LARGER[unit]
    elif unit in SMALLER and 0 < abs(size) < 1:
        size, unit, digits = size * 1000, SMALLER[unit], 0
    text = spoken_number(size, digits)
    if not unit:
        return text
    one, many = UNITS.get(unit, (plain(unit, 20),) * 2)
    return f"{text} {one if text == '1' else many}"


def duration(minutes: float) -> str:
    hours, rest = divmod(max(0, round(minutes)), 60)
    parts = [amount(hours, "h")] if hours else []
    if rest or not hours:
        parts.append(amount(rest, "min"))
    return " und ".join(parts)


def spoken_day(day: date) -> str:
    distance = (day - dt_util.now().date()).days
    if distance in (-1, 0, 1):
        return ("gestern", "heute", "morgen")[distance + 1]
    if 1 < distance < 7:
        return f"am {WEEKDAYS[day.weekday()]}"
    return f"am {day.day}.{day.month}."


def moment(stamp: datetime) -> str:
    local = dt_util.as_local(stamp)
    return f"{spoken_day(local.date())} um {local:%H:%M} Uhr"


def listing(names: list[str], word: str = "und") -> str:
    return f" {word} ".join((", ".join(names[:-1]), names[-1])) if len(names) > 1 else "".join(names)
