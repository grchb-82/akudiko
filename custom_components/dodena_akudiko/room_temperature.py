"""Questions about the temperature of a room, for example "Welche Temperatur?", answered without the language model.

The sensor that is set at the device counts first, then the thermostat of the room, then the temperature
sensor in it. If several of them show different values, the language model has to find out which one.
"""
from __future__ import annotations

import re

from homeassistant.helpers import area_registry as ar

from .const import TEMPERATURE_CONFIG_NAME
from .dodena.values import number, plain, spoken_number
from .policy import Denied
from .sentences import IN, words

LONGEST = 14                         # words of a question
NOW = r"(?: (?:gerade|aktuell|momentan|denn|so|es|drinnen|im (?:raum|zimmer)))*"
ROOM = rf"(?: {IN} (?P<room>.+?))?"
WARMTH = r"(?:(?:aktuelle|momentane|jetzige) )?(?:raum|zimmer)?temperatur"
SENTENCES = tuple(re.compile(pattern) for pattern in (
    rf"(?:(?:welche|wie (?:hoch )?ist die|was ist die|(?:(?:kannst du|könntest du) )?(?:sage?|nenne?) (?:mir |uns )?die|die) )?{WARMTH}"
    rf"(?: (?:ist|haben wir|hat|herrscht))?{NOW}{ROOM}{NOW}(?: (?:ist|sagen|nennen))?",
    rf"wie (?:warm|kalt) (?:ist|haben wir)(?: es)?{NOW}{ROOM}{NOW}",
    rf"wie ?viel grad (?:sind|ist|hat|haben wir|herrschen)(?: es)?{NOW}{ROOM}{NOW}"))


def temperature_question(text: str) -> tuple[str | None] | None:
    """The named room or None, in a tuple, if the present temperature of a room is asked for."""
    sentence = words(text)
    if len(sentence.split()) > LONGEST:
        return None
    match = next((found for pattern in SENTENCES if (found := pattern.fullmatch(sentence))), None)
    return (match["room"],) if match else None


class RoomTemperature:
    def __init__(self, management):
        self.m = management
        self.c = management.c

    def answer(self, pod: str, room: str | None) -> str | None:
        """ "Hier sind es 17 Grad.", or None if it is not clear which value is meant."""
        origin = self.c.verify_origin(pod)
        area = origin if room is None else self.c.area_by_name(room)
        value = self.value(pod, area, area == origin)
        if value is None:
            return None
        degrees = f"{spoken_number(value)} Grad"
        return f"Hier sind es {degrees}." if area == origin else f"{plain(ar.async_get(self.c.hass).async_get_area(area).name)}: {degrees}."

    def value(self, pod: str, area: str, own: bool) -> float | None:
        if own and (value := self.read(pod, self.m.state(pod, "text", TEMPERATURE_CONFIG_NAME))) is not None:
            return value
        for domain in ("climate", "sensor"):
            values = {value for entity_id in self.c.entities_of(domain, area) if (value := self.read(pod, entity_id)) is not None}
            if len(values) == 1:
                return values.pop()
        return None

    def read(self, pod: str, entity_id: str | None) -> float | None:
        """Temperature in degrees Celsius that everybody at this device may hear."""
        try:
            state = self.c.require(pod, entity_id, write=False)
        except Denied:
            return None
        if state.domain == "climate":
            return number(state.attributes.get("current_temperature")) if self.c.hass.config.units.temperature_unit == "°C" else None
        if state.attributes.get("device_class") != "temperature" or state.attributes.get("unit_of_measurement") != "°C":
            return None
        return number(state.state)
