"""Which rooms a spoken request is about, while the language model works on it.

A named room counts. Without one only the room of the asked device counts, and
beyond it devices that clearly exist only once in the house.
"""
from __future__ import annotations

import re
import time

from homeassistant.helpers import area_registry as ar, entity_registry as er

from .const import READ_DOMAINS

FOLLOW_UP = 60.0     # seconds in which "yes" belongs to the question before it
HERE = re.compile(r"\b(?:hier|diese[mnrs]? (?:raum|zimmer))\b")
# Things that every room can have. Such a word never points to one single device.
COMMON = re.compile(
    r"(?:decken|steh|tisch|wand|nacht)?(?:licht\w*|lampe\w*|leuchte\w*|beleuchtung)|thermostat\w*|heizung\w*|heizkörper\w*|"
    r"\w*temperatur\w*|grad|warm\w*|kalt\w*|heiß\w*|wärm\w*|kält\w*|luftfeucht\w*|feucht\w*|steckdose\w*|schalter\w*|"
    r"sensor\w*|fenster\w*|tür\w*|rollo\w*|rollladen\w*|jalousie\w*|gerät\w*|status|batterie\w*|akku\w*|leistung|"
    r"verbrauch|energie|programm\w*|modus|raum|zimmer|aktuell\w*|home|assistant|akudiko|computer")
# Different words for the same appliance
SAME = ({"geschirrspüler", "spülmaschine", "geschirrspülmaschine", "geschirrspueler", "spuelmaschine", "dishwasher"},
        {"waschmaschine", "washer"}, {"trockner", "wäschetrockner", "dryer"}, {"kühlschrank", "fridge"},
        {"fernseher", "fernsehgerät", "tv"}, {"kaffeemaschine", "kaffeevollautomat"},
        {"staubsauger", "saugroboter", "staubsaugerroboter"}, {"backofen", "ofen", "oven"}, {"auto", "wagen"})
# Parts that may follow the name of a room in one word, e.g. Küchenlicht
JOINED = (r"(?:n|en|s)?(?:licht\w*|lampe\w*|leuchte\w*|beleuchtung|thermostat|heizung|heizkörper|temperatur|steckdose\w*|"
          r"schalter|fenster|tür|rollo\w*|jalousie)?")
MIN_WORD = 4


def plain(text: str) -> str:
    return " ".join(re.findall(r"[\w-]+", text.casefold()))


class Scope:
    def __init__(self, management):
        self.c = management.c
        self.clock = time.monotonic
        self.sentences: dict[str, str] = {}               # device -> request the model works on
        self.last: dict[str, tuple[float, str]] = {}      # device -> time and text of the last talk
        self.known: dict[str, tuple[set[str], set[str]]] = {}   # device -> rooms and single devices of the request

    def begin(self, pod: str, text: str, confirmation: bool) -> None:
        at, before = self.last.get(pod, (0.0, ""))
        if confirmation and self.clock() - at <= FOLLOW_UP:
            text = f"{text} {before}"
        self.sentences[pod] = plain(text)
        self.known.pop(pod, None)

    def end(self, pod: str, answer: str | None) -> None:
        self.known.pop(pod, None)
        if (sentence := self.sentences.pop(pod, None)) is not None:
            self.last[pod] = self.clock(), f"{sentence} {answer or ''}"

    def understood(self, pod: str) -> tuple[set[str], set[str]] | None:
        """Rooms and single devices of the request; None without a known sentence, e.g. of another agent."""
        if (sentence := self.sentences.get(pod)) is None:
            return None
        if pod not in self.known:
            self.known[pod] = self.rooms(pod, sentence), self.single(sentence)
        return self.known[pod]

    def rooms(self, pod: str, sentence: str) -> set[str]:
        """Areas the request is about."""
        named, rest = set(), sentence
        # The longest name first, so "Bad Eltern" is not taken for "Bad".
        areas = [(plain(name), area.id) for area in ar.async_get(self.c.hass).async_list_areas()
                 for name in {area.name, *area.aliases}]
        for name, area_id in sorted(areas, key=lambda pair: -len(pair[0])):
            if name:
                rest, hits = re.subn(rf"(?<![\w-]){re.escape(name)}{JOINED}(?![\w-])", " ", rest)
                if hits:
                    named.add(area_id)
        origin = self.c.verify_origin(pod)
        return named | ({origin} if not named or HERE.search(sentence) else set())

    def room_allowed(self, pod: str, area: str) -> bool:
        found = self.understood(pod)
        return found is None or area in found[0]

    def mentions(self, pod: str, *names: str | None) -> bool:
        """Whether one of the names was really said."""
        sentence = self.sentences.get(pod)
        return sentence is None or any(name and plain(name) in sentence for name in names)

    def names(self, entity) -> set[str]:
        """Words in the name and the aliases of an entity."""
        state = self.c.hass.states.get(entity.entity_id)
        titles = [state.name if state else "", *(alias for alias in entity.aliases or () if isinstance(alias, str))]
        return set(plain(" ".join(titles)).replace("-", " ").split())

    @staticmethod
    def same(word: str, name: str) -> bool:
        """Equal, a plural, the same appliance or the beginning of a longer word."""
        if word == name or any(word in group and name in group for group in SAME):
            return True
        return len(name) > MIN_WORD and (word.startswith(name) and len(word) - len(name) <= 2
                                         or name.startswith(word) and len(word) > MIN_WORD)

    def single(self, sentence: str) -> set[str]:
        """Entities that the request names and that exist in one single other room."""
        spoken = {word for part in sentence.split() for word in part.split("-")
                  if len(word) >= MIN_WORD or word == "tv"}
        spoken = {word for word in spoken if not COMMON.fullmatch(word)}
        entities = [(entity.entity_id, area, self.names(entity)) for entity in er.async_get(self.c.hass).entities.values()
                    if entity.domain in READ_DOMAINS and not entity.disabled_by
                    and (area := self.c.clear_area(entity.entity_id))] if spoken else []
        result = set()
        for word in spoken:
            hits = [(entity_id, area) for entity_id, area, names in entities if any(self.same(word, name) for name in names)]
            if len({area for _, area in hits}) == 1:
                result.update(entity_id for entity_id, _ in hits)
        return result

    def allows(self, pod: str, entity_id: str, area: str) -> bool:
        found = self.understood(pod)
        return found is None or area in found[0] or entity_id in found[1]

    def hint(self, pod: str) -> str | None:
        """What the model shall say if a device is missing in the list."""
        if (found := self.understood(pod)) is None:
            return None
        areas = ar.async_get(self.c.hass)
        names = [area.name for area_id in found[0] if (area := areas.async_get_area(area_id))]
        return (f"Only devices of {', '.join(sorted(names))} and devices that exist once in the house are listed. If the "
                "requested device is missing, never use another one; say in one sentence that it does not exist in this "
                "room or is not released, and that the user should name the room.")
