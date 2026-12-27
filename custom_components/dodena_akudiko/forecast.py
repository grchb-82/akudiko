"""Weather for the display and for spoken answers: now, the next hours and the next days."""
from datetime import timedelta
import logging
import math

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.sun import is_up
from homeassistant.util import dt as dt_util

from .const import WEATHER_DAYS_NAME, WEATHER_HOURS_NAME, WEATHER_NAME
from .dodena.values import WEEKDAYS

_LOGGER = logging.getLogger(__name__)
# Transferred as a letter, "a" first. Same order as Condition in weather.h.
CONDITIONS = ("clear-night", "cloudy", "exceptional", "fog", "hail", "lightning", "lightning-rainy",
              "partlycloudy", "pouring", "rainy", "snowy", "snowy-rainy", "sunny", "windy", "windy-variant")
HOURS = 5
SCAN_HOURS, SCAN_DAYS = 24, 6     # views "Stunden" and "Tage"
SPOKEN_HOURS, SPOKEN_DAYS = 36, 7
# In the order of CONDITIONS
GERMAN = dict(zip(CONDITIONS, ("klar", "bewölkt", "außergewöhnlich", "Nebel", "Hagel", "Gewitter", "Gewitter mit Regen", "teils bewölkt",
                               "starker Regen", "Regen", "Schnee", "Schneeregen", "sonnig", "windig", "windig und bewölkt")))
INCH = 25.4
REFRESH = 600.0      # seconds between two requests to the weather entity
DAILY, HOURLY = 1, 2  # WeatherEntityFeature
NO_SOURCE, NO_DATA = "!Keine Quelle", "!Keine Daten"


def suitable(state) -> bool:
    """Whether a weather entity offers the hourly and the daily forecast."""
    features = state.attributes.get("supported_features", 0) if state else 0
    return bool(features & DAILY and features & HOURLY)


def letter(condition) -> str:
    return chr(ord("a") + CONDITIONS.index(condition)) if condition in CONDITIONS else "-"


def degrees(value) -> str:
    """Whole degrees; empty if the source supplies no usable value."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return ""
    return str(round(value)) if abs(value) < 199 else ""


def tenths(value, limit: int) -> str:
    """Tenths of a degree or millimetre as a whole number; empty if unknown."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return ""
    return str(max(-limit, min(limit, round(value * 10))))


class WeatherReport:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.source = None            # entity and time of its last change
        self.requested = -math.inf
        self.forecasts: dict[str, list] = {}

    def clear(self):
        self.source, self.requested, self.forecasts = None, -math.inf, {}

    async def update(self):
        text = await self.text()
        ready = not text.startswith("!")
        views = {WEATHER_HOURS_NAME: self.hours() if ready else "", WEATHER_DAYS_NAME: self.days() if ready else ""}
        for pod in self.c.options.get("pods", {}):
            await self.m.sync_text(pod, WEATHER_NAME, text)
            for name, value in views.items():
                if self.m.offers(pod, "text", name):
                    await self.m.sync_text(pod, name, value)

    async def text(self) -> str:
        """Format described in weather.h."""
        entity_id = self.c.options.get("weather")
        if not entity_id:
            return NO_SOURCE
        state = self.c.hass.states.get(entity_id)
        if not state or state.state in ("unavailable", "unknown"):
            return NO_DATA
        await self._request(entity_id, state)
        now = dt_util.utcnow()
        hours = [f"{dt_util.as_local(time).hour},{self._letter(entry, time)},{degrees(entry.get('temperature'))}"
                 for time, entry in self._entries("hourly") if time > now][:HOURS]
        tomorrow = dt_util.as_local(now).date() + timedelta(days=1)
        day = next((entry for time, entry in self._entries("daily") if dt_util.as_local(time).date() == tomorrow), {})
        return "|".join((
            self._letter({"condition": state.state}, now), degrees(state.attributes.get("temperature")), ";".join(hours),
            f"{letter(day.get('condition'))},{degrees(day.get('temperature'))},{degrees(day.get('templow'))}"))

    def rain(self, entry) -> str:
        """Amount in tenths of a millimetre."""
        state = self.c.hass.states.get(self.c.options.get("weather"))
        amount = entry.get("precipitation")
        if state and state.attributes.get("precipitation_unit") == "in" and isinstance(amount, (int, float)):
            amount *= INCH
        return tenths(amount, 999)

    def hours(self) -> str:
        """The next 24 hours; format described in weather_forecast.h."""
        now = dt_util.utcnow()
        found = [(time, entry) for time, entry in self._entries("hourly") if time > now][:SCAN_HOURS]
        # The scale has equal steps; a gap in the data would shift all later hours.
        if len(found) < SCAN_HOURS or found[-1][0] - found[0][0] != timedelta(hours=SCAN_HOURS - 1):
            return ""
        warmth = [tenths(entry.get("temperature"), 999) for _, entry in found]
        if "" in warmth:
            return ""
        return "|".join((str(dt_util.as_local(found[0][0]).hour), "".join(self._letter(entry, time) for time, entry in found),
                         ",".join(warmth), ",".join(self.rain(entry) for _, entry in found)))

    def days(self) -> str:
        """The six days after today; format described in weather_forecast.h."""
        today, result = dt_util.now().date(), []
        for time, entry in self._entries("daily"):
            day = dt_util.as_local(time).date()
            high, low = tenths(entry.get("temperature"), 999), tenths(entry.get("templow"), 999)
            if day > today and high and low and len(result) < SCAN_DAYS:
                result.append(f"{day.weekday()},{letter(entry.get('condition'))},{high},{low},{self.rain(entry)}")
        return ";".join(result)

    async def _request(self, entity_id, state):
        """Ask again after a change of the source or after some time."""
        now, source = self.m.anchors.clock(), (entity_id, state.last_updated)
        if source == self.source and now - self.requested < REFRESH:
            return
        if self.source and self.source[0] != entity_id:
            self.forecasts = {}
        self.source, self.requested = source, now
        for kind in ("hourly", "daily"):
            try:
                answer = await self.c.hass.services.async_call(
                    "weather", "get_forecasts", {"entity_id": entity_id, "type": kind},
                    blocking=True, return_response=True)
                self.forecasts[kind] = answer[entity_id]["forecast"] or []
            except (HomeAssistantError, KeyError, TypeError):
                _LOGGER.debug("Weather forecast unavailable: %s", kind)
                self.forecasts.pop(kind, None)

    def _entries(self, kind):
        """Forecast entries with a valid time, in ascending order."""
        entries = []
        for entry in self.forecasts.get(kind, []):
            if time := dt_util.parse_datetime(str(entry.get("datetime", ""))):
                entries.append((time if time.tzinfo else dt_util.as_utc(time), entry))
        return sorted(entries, key=lambda pair: pair[0])

    def _letter(self, entry, time) -> str:
        """Some sources report "sunny" at night as well."""
        condition = entry.get("condition")
        return letter("clear-night" if condition == "sunny" and not is_up(self.c.hass, time) else condition)

    def spoken(self) -> dict:
        """Present weather, the next hours and the next days for the language model."""
        state = self.c.hass.states.get(self.c.options.get("weather") or "")
        if state is None or state.state in ("unavailable", "unknown"):
            return {"result": "no weather source"}
        unit = state.attributes.get("wind_speed_unit") or ""

        def entry_text(entry: dict) -> dict:
            values = {"weather": GERMAN.get(entry.get("condition")), "temperature": entry.get("temperature"),
                      "lowest": entry.get("templow"), "rain_mm": entry.get("precipitation"),
                      "rain_probability": entry.get("precipitation_probability"),
                      "wind": f"{entry['wind_speed']} {unit}".strip() if entry.get("wind_speed") is not None else None}
            return {key: value for key, value in values.items() if value is not None}
        now, today = dt_util.utcnow(), dt_util.now().date()
        hours = [{"time": f"{dt_util.as_local(time):%a %H:%M}", **entry_text(entry)}
                 for time, entry in self._entries("hourly") if time > now - timedelta(hours=1)][:SPOKEN_HOURS]
        days = [{"day": dt_util.as_local(time).date().isoformat(), "name": WEEKDAYS[dt_util.as_local(time).weekday()], **entry_text(entry)}
                for time, entry in self._entries("daily") if dt_util.as_local(time).date() >= today][:SPOKEN_DAYS]
        present = {key: state.attributes.get(key) for key in ("temperature", "apparent_temperature", "humidity", "wind_speed", "uv_index")}
        return {"now": {"weather": GERMAN.get(state.state), **{key: value for key, value in present.items() if value is not None}},
                "hours": hours, "days": days}
