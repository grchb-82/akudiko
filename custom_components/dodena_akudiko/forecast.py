"""Weather for the pod display: now, the next five hours and tomorrow."""
from datetime import timedelta
import logging
import math

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.sun import is_up
from homeassistant.util import dt as dt_util

from .const import WEATHER_NAME

_LOGGER = logging.getLogger(__name__)
# Transferred as a letter, "a" first. Same order as Condition in weather.h.
CONDITIONS = ("clear-night", "cloudy", "exceptional", "fog", "hail", "lightning", "lightning-rainy",
              "partlycloudy", "pouring", "rainy", "snowy", "snowy-rainy", "sunny", "windy", "windy-variant")
HOURS = 5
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
        for pod in self.c.options.get("pods", {}):
            await self.m.sync_text(pod, WEATHER_NAME, text)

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
