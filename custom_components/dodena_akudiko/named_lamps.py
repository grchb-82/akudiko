"""One lamp that is called by its name, for example "Stehlampe an", switched without the language model.

A lamp of the own room counts first, as with every command without a room. One in another room is only
switched if the room is named, or if its name exists once in the house and says more than "Stehlampe".
Whatever remains unclear is left to the language model, which can ask.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

from homeassistant.helpers import area_registry as ar, entity_registry as er

from .scope import COMMON
from .sentences import IN, STATE, words

VERB = r"(?:(?:kannst du |könntest du )?(?:(?:mache?|schalte?) )?)"
SENTENCES = tuple(re.compile(pattern) for pattern in (
    rf"{VERB}(?P<lamp>.+?) {STATE}",                       # (Schalte die) Stehlampe (im Büro) an
    rf"{VERB}(?P<lamp>.+?) {STATE} (?P<place>{IN} .+)",    # Stehlampe an im Büro
))
SMALL = frozenset("die das der den dem des im in vom von meine mein meinen unsere unser unseren".split())


@dataclass(frozen=True)
class Lamp:
    entity_id: str
    area: str
    room_named: bool


def split(text: str) -> list[str]:
    return [word for word in words(text).replace("-", " ").split() if word not in SMALL]


def alike(spoken: list[str], title: list[str]) -> bool:
    """The same words in any order, or split differently: "Steh Lampe" and "Stehlampe"."""
    return bool(title) and (sorted(spoken) == sorted(title) or "".join(spoken) == "".join(title))


def lamp_command(text: str) -> tuple[str, list[str]] | None:
    """Operation and the words that may name a lamp; whether one is called like that is decided later."""
    sentence = words(text)
    for pattern in SENTENCES:
        if match := pattern.fullmatch(sentence):
            name = split(f"{match['lamp']} {match.groupdict().get('place') or ''}")
            return ("turn_off" if match["state"] == "aus" else "turn_on", name) if name else None
    return None


def kind_only(spoken: list[str]) -> bool:
    """Whether a name like "Stehlampe" or "Lampe 2" fits lamps in every room."""
    return bool(COMMON.fullmatch("".join(spoken))) or all(word.isdigit() or COMMON.fullmatch(word) for word in spoken)


class NamedLamps:
    def __init__(self, management):
        self.m = management
        self.c = management.c

    def lamps(self, spoken: list[str]) -> list[Lamp]:
        """All lamps in rooms that are called like this."""
        areas, switches, found = ar.async_get(self.c.hass), self.c.light_switches, []
        for entity in er.async_get(self.c.hass).entities.values():
            if entity.disabled_by or entity.domain != "light" and entity.entity_id not in switches:
                continue
            if (area := areas.async_get_area(self.c.clear_area(entity.entity_id) or "")) is None:
                continue
            hits = [self.called(spoken, split(title), split(room))
                    for title in self.m.scope.titles(entity) for room in (area.name, *area.aliases)]
            if any(hit is not None for hit in hits) and entity.entity_id in self.c.lights(area.id):
                found.append(Lamp(entity.entity_id, area.id, True in hits))
        return found

    @staticmethod
    def called(spoken: list[str], title: list[str], room: list[str]) -> bool | None:
        """Whether the room was said together with the name of a lamp; None if another name was said."""
        # The room may be a part of the name of the lamp, and may be said or not.
        name = [word for word in title if word not in room]
        rest = [word for word in spoken if word not in room]
        if name and room and all(word in spoken for word in room) and alike(rest, name):
            return True
        return False if name and (alike(spoken, name) or alike(spoken, title)) else None

    def meant(self, pod: str, spoken: list[str], areas: set[str]) -> str | None:
        """The one lamp that is clearly meant."""
        if not (found := self.lamps(spoken)):
            return None
        origin = self.c.verify_origin(pod)
        near = [lamp for lamp in found if lamp.room_named] or [lamp for lamp in found if lamp.area in (areas or {origin})]
        choice = [lamp for lamp in near or found if self.c.permitted(pod, lamp.entity_id)]
        if near and not choice:
            # Whoever is in the room gets to know why its lamp cannot be switched.
            choice = [lamp for lamp in near if lamp.area == origin or self.c.code_missing(pod, lamp.entity_id)]
        elif not near and (areas or kind_only(spoken)):
            return None
        return choice[0].entity_id if len(choice) == 1 else None
