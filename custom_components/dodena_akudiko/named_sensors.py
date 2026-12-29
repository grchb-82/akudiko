"""Questions about the value of a sensor that is called by its name or an alias, for example "Aktuelle Ladeleistung der Wallbox".

Only numbers and points in time are meant, and only if every word of the sentence belongs to the name or
asks for the present value. Everything else, such as "gestern", is left to the language model.
"""
from __future__ import annotations

import re

from homeassistant.core import State
from homeassistant.helpers import entity_registry as er

from .dodena.values import MISSING, number, plain, readable
from .named_helpers import FILL as VALUE, split
from .policy import Denied
from .refusal import Refusal, refusal
from .scope import COMMON, akin

FILL = VALUE - {"wer", "wem", "wen", "heute"} | frozenset(
    "wieviel viel viele hoch groß lang lange weit voll stark noch jetzt derzeit derzeitige derzeitiger derzeitiges "
    "aktuelle aktueller aktuelles aktuellen momentane momentaner momentanes beträgt liegt zeigt zeige gib bitte wann".split())
TIMES = frozenset({"timestamp", "date"})
MOST = 3                                     # sensors in one answer; with more of them nobody knows which one is meant
# What the administrator can change; other reasons stay a secret.
OPEN_REASONS = frozenset({"target area missing", "unclassified target", "target not approved", "conflicting area assignment"})
SIGNS = re.compile(r"[^\w\s-]+")


def title_words(title: str) -> list[str]:
    return split(SIGNS.sub(" ", title))


def distance(sentence: list[str], title: str) -> int | None:
    """Number of words of a title that were not said, or None if the sentence is about something else."""
    known, wanted = title_words(title), [word for word in sentence if word not in FILL]
    # "Mit Klima" and "ohne Klima" are different values.
    if "ohne" in known and "ohne" not in sentence and "mit" in sentence:
        return None
    if not known or not wanted or not all(any(akin(word, part) for part in known) for word in wanted):
        return None
    important = [part for part in known if part not in FILL and part != "ohne"]
    said = [part for part in important if any(akin(word, part) for word in wanted)]
    left = len(important) - len(said)
    # A single word is enough only if it is the whole name and no word that every room could use.
    if len(said) >= 2 or said and not left and not COMMON.fullmatch(said[0]):
        return left
    return None


class NamedSensors:
    def __init__(self, management):
        self.m = management
        self.c = management.c

    @staticmethod
    def has_value(state: State) -> bool:
        """A number or a point in time, also if it is not known at the moment."""
        return (number(state.state) is not None or state.attributes.get("device_class") in TIMES
                or state.state in MISSING and bool(state.attributes.get("unit_of_measurement")))

    def meant(self, text: str) -> dict[str, str]:
        """Sensors that a sentence is about -> the title that fits best."""
        sentence, best = split(text), {}
        for entity in er.async_get(self.c.hass).entities.values():
            state = self.c.hass.states.get(entity.entity_id) if entity.domain == "sensor" and not entity.disabled_by else None
            if state is None or not self.has_value(state) or "wann" in sentence and state.attributes.get("device_class") not in TIMES:
                continue
            fitting = [(left, title) for title in self.m.scope.titles(entity) if (left := distance(sentence, title)) is not None]
            if fitting:
                best[entity.entity_id] = min(fitting, key=lambda pair: pair[0])
        nearest = min((left for left, _ in best.values()), default=0)
        return {entity_id: title for entity_id, (left, title) in best.items() if left == nearest}

    def answer(self, pod: str, text: str) -> str | None:
        """Present values, or None if the language model has to find out what is meant."""
        self.c.verify_origin(pod)
        found = []
        for entity_id, title in self.meant(text).items():
            try:
                found.append((title, self.c.require(pod, entity_id, write=False)))
            except Denied as err:
                if str(err) == "unavailable" and self.m.personal_reminders.conditions.readable_at(pod, entity_id):
                    found.append((title, self.c.hass.states.get(entity_id)))
        # Two sensors with the same name could not be told apart in the answer.
        if not 1 <= len(found) <= MOST or len({title.casefold() for title, _ in found}) < len(found):
            return None
        return " ".join(f"{plain(title)}: {'Das ist gerade nicht bekannt' if state.state in MISSING else readable(state)}."
                        for title, state in found)

    def problem(self, pod: str, text: str) -> Refusal | None:
        """Why a sensor with this name could not be read, for an answer that would otherwise be "keine Daten"."""
        for entity_id, title in self.meant(text).items():
            try:
                self.c.require(pod, entity_id, write=False)
            except Denied as err:
                if str(err) in OPEN_REASONS:
                    return refusal(plain(title), err)
        return None
