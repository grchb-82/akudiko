"""Rooms, floors and the whole house as somebody says them, also slightly misheard."""
from __future__ import annotations

from difflib import SequenceMatcher
import re

from homeassistant.helpers import area_registry as ar, floor_registry as fr

ALIKE, AHEAD = 0.84, 0.08      # similarity of a misheard name, and its distance to the second best one
ALIKE_SHORT = 0.8              # one wrong letter of up to six
SHORTEST = 5                   # letters; shorter names are too easily confused
HOUSE = re.compile(r"\b(?:überall|(?:im |das |in dem )?(?:ganzen?|gesamten?|kompletten?) hause?|im hause?|hausweit|"
                   r"(?:in )?(?:allen? (?:räumen?|zimmern?)|jedem (?:raum|zimmer)))\b")
LEVEL = re.compile(r"\b(?:(?P<here>hier) )?(?P<level>oben|unten)\b")
OWN_FLOOR = re.compile(r"\b(?:auf |in )?diese[mnrs]? (?:etage|stockwerk|geschoss)\b")
DECK = re.compile(r"\b(?:auf )?deck (?P<minus>minus |-)?(?P<deck>\d|null|eins|zwei|drei|vier|fünf|sechs)\b")
# "Alle Lichter auf der 3 aus"; only counts if there is such a deck.
ON_DECK = re.compile(r"\bauf (?:der|dem) (?P<minus>minus )?(?P<deck>\d|null|eins|zwei|drei|vier|fünf|sechs)\b(?! (?:uhr|prozent|grad|minuten|liste))")
DIGITS = {name: number for number, name in enumerate(("null", "eins", "zwei", "drei", "vier", "fünf", "sechs"))}
BEFORE = r"(?:(?:im|in|auf|der|dem|den|das|die|vom|ganzen?) )*"
HERE = re.compile(r"\b(?:hier|diese[mnrs]? (?:raum|zimmer))\b")
# Word after which a room is named, for example "im Schlavzimmer"
NAMED = re.compile(r"\b(?:im|in der|in dem|in den|vom|fürs?|für das) (\w+(?: \w+)?)")


def plain(text: str) -> str:
    return " ".join(re.findall(r"[\w-]+", text.casefold()))


def most_alike(spoken: str, names) -> str | None:
    """The one name that was probably meant; None if none or several resemble it."""
    if len(spoken) < SHORTEST:
        return None
    ranked = sorted(((SequenceMatcher(None, spoken, name).ratio(), name) for name in names if len(name) >= SHORTEST), reverse=True)
    if not ranked or ranked[0][0] < (ALIKE_SHORT if len(ranked[0][1]) <= 6 else ALIKE) or len(ranked) > 1 and ranked[0][0] - ranked[1][0] < AHEAD:
        return None
    return ranked[0][1]


class Places:
    def __init__(self, coordinator):
        self.c = coordinator

    def names(self) -> dict[str, str]:
        """Name or alias of every room -> area; ambiguous ones are left out."""
        found: dict[str, set[str]] = {}
        for area in ar.async_get(self.c.hass).async_list_areas():
            for name in {area.name, *area.aliases}:
                if plain(name):
                    found.setdefault(plain(name), set()).add(area.id)
        return {name: next(iter(ids)) for name, ids in found.items() if len(ids) == 1}

    def room(self, spoken: str) -> str | None:
        """Area of a spoken name, also of a slightly misheard one."""
        names, wanted = self.names(), plain(spoken)
        if wanted in names:
            return names[wanted]
        alike = most_alike(wanted, names)
        return names[alike] if alike else None

    def misheard(self, sentence: str) -> str | None:
        """Area of a room that is named after a preposition and only resembles a known one."""
        names = self.names()
        for match in NAMED.finditer(sentence):
            for spoken in (match[1], match[1].split()[0]):
                if alike := most_alike(spoken, names):
                    return names[alike]
        return None

    def wide(self, pod: str, sentence: str) -> tuple[set[str], str] | None:
        """Rooms of a floor or of the whole house, and the sentence without these words."""
        areas = list(ar.async_get(self.c.hass).async_list_areas())
        if HOUSE.search(sentence):
            return {area.id for area in areas}, self.without(HOUSE, sentence)
        for pattern in (DECK, ON_DECK):
            if (match := pattern.search(sentence)) and (found := self.of_deck(match)):
                return found, self.without(pattern, sentence)
            if match and pattern is DECK:
                return None
        floors = list(fr.async_get(self.c.hass).async_list_floors())
        for name, floor in sorted(((plain(name), floor) for floor in floors for name in {floor.name, *floor.aliases}),
                                  key=lambda pair: -len(pair[0])):
            pattern = re.compile(rf"\b{BEFORE}{re.escape(name)}(?![\w-])") if name else None
            if pattern and pattern.search(sentence):
                return self.on({floor.floor_id}, areas), self.without(pattern, sentence)
        return self.relative(pod, sentence, floors, areas)

    def of_deck(self, match: re.Match) -> set[str]:
        """Areas of the deck that was named; empty if there is none."""
        number = DIGITS.get(match["deck"])
        deck = (int(match["deck"]) if number is None else number) * (-1 if match["minus"] else 1)
        options = self.c.options
        found = {config["area"] for source in ("pods", "anchors") for config in options.get(source, {}).values()
                 if config.get("deck") == deck and config.get("area")}
        return found | {area for area, room in options.get("rooms", {}).items() if room["deck"] == deck}

    def relative(self, pod: str, sentence: str, floors: list, areas: list) -> tuple[set[str], str] | None:
        """ "oben" and "unten", as seen from the asked device."""
        own = ar.async_get(self.c.hass).async_get_area(self.c.verify_origin(pod))
        present = next((floor for floor in floors if own and floor.floor_id == own.floor_id), None)
        if present is None:
            return None
        if OWN_FLOOR.search(sentence):
            return self.on({present.floor_id}, areas), self.without(OWN_FLOOR, sentence)
        if (match := LEVEL.search(sentence)) is None or present.level is None:
            return None
        others = {floor.floor_id for floor in floors if floor.level is not None
                  and (floor.level > present.level if match["level"] == "oben" else floor.level < present.level)}
        # On the highest floor "oben" is the own one.
        chosen = {present.floor_id} if match["here"] or not others else others
        return self.on(chosen, areas), self.without(LEVEL, sentence)

    @staticmethod
    def on(floors: set[str], areas: list) -> set[str]:
        return {area.id for area in areas if area.floor_id in floors}

    @staticmethod
    def without(pattern: re.Pattern, sentence: str) -> str:
        return " ".join(pattern.sub(" ", sentence).split())
