"""Ends the night mode of a device by daylight: with the light sensors of its room, otherwise at sunrise."""
import logging
import math

from homeassistant.helpers.sun import is_up

from .const import DAYLIGHT_OPTION, NIGHT_NAME

_LOGGER = logging.getLogger(__name__)
DEFAULT_LUX = 300
BRIGHT_FOR = 300.0     # seconds; a lamp or a cloud must not decide


class Daylight:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.waiting: set[str] = set()              # devices that have been dark since the night mode was last ended
        self.bright_since: dict[str, float] = {}

    async def update(self) -> None:
        up, now = is_up(self.c.hass), self.m.anchors.clock()
        for pod, config in self.c.options.get("pods", {}).items():
            light = self.light(config.get("area"))
            limit = self.c.options.get(DAYLIGHT_OPTION, DEFAULT_LUX)
            # In the evening a lamp can be as bright as daylight; the sun has to be up, too.
            if not up or light is not None and light < limit / 2:
                self.waiting.add(pod)
            if not up or light is not None and light < limit:
                self.bright_since.pop(pod, None)
                continue
            since = self.bright_since.setdefault(pod, now)
            # A night mode that was switched on by day stays on until the next morning.
            if pod not in self.waiting or light is not None and now - since < BRIGHT_FOR:
                continue
            if self.m.state(pod, "switch", NIGHT_NAME) != "on":
                self.waiting.discard(pod)
                continue
            try:
                await self.m.set_pod_entity(pod, "switch", NIGHT_NAME, "turn_off")
                self.waiting.discard(pod)
            except Exception as err:
                _LOGGER.debug("Night mode could not be ended: %s", type(err).__name__)

    def light(self, area: str | None) -> float | None:
        """Brightest value of the light sensors in a room; None without a working sensor."""
        values = []
        for entity_id in self.c.entities_of("sensor", area) if area else ():
            state = self.c.hass.states.get(entity_id)
            if state and state.attributes.get("device_class") == "illuminance":
                try:
                    value = float(state.state)
                except ValueError:
                    continue
                if math.isfinite(value):
                    values.append(value)
        return max(values, default=None)
