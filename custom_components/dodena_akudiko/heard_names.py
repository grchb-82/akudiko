"""Names of devices that the speech recognition has misheard, for example "Steh Lampen Büro" for "Stehlampe Büro".

Only released devices count. In the room of the user, and for a name that exists once in the house, a smaller
resemblance is enough. A question is answered with the right name; something is only switched after a clear yes.
"""
from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
import re
import time

from homeassistant.helpers import entity_registry as er

from .const import CONFIRMED, READ_DOMAINS
from .dodena.values import plain
from .named_helpers import FILL
from .named_lamps import kind_only, lamp_command, split
from .places import AHEAD, ALIKE
from .policy import Denied
from .refusal import refusal
from .sentences import words

CONFIRM_WITHIN = 60.0
SAME_ROOM, ONCE = 0.62, 0.70         # resemblance that is enough there; everywhere else it is ALIKE
LONG_ENOUGH = 8                      # letters; shorter names resemble each other too easily
REST = 0.5                           # resemblance of what is left without the words that are the same
MOST_WORDS, LONGEST = 4, 12          # words of a name within a sentence, and of a sentence that is searched
# A name neither begins nor ends with them.
NO_NAME = FILL | {"aus", "noch", "schon", "da", "du", "ich", "kannst", "mach", "mache", "schalte"}
SWITCHED = frozenset({"light", "switch", "input_boolean", "fan", "media_player", "scene"})
# With the same name the lamp is meant, not its sensors.
FIRST = ("light", "switch", "climate", "cover", "fan", "media_player", "input_boolean", "scene")
# Mark of a device at the beginning of its name, for example "BULB-51-Nachttisch"
MARK = re.compile(r"^[A-Z]{2,6}[-_ ]?\d+[-_ ]+(?=\w)")


@dataclass(frozen=True)
class Named:
    """A released entity with one of its names."""
    entity_id: str
    title: str
    near: bool                       # in the room of the user


def letters(text: str) -> str:
    return "".join(words(text).replace("-", " ").split())


def resemblance(spoken: str, title: str) -> float:
    """How much a name sounds like what was said, from 0 to 1. Another number is another device."""
    said, known = split(spoken), split(title)
    if not said or not known or re.findall(r"\d+", spoken) != re.findall(r"\d+", title):
        return 0.0
    same = set(said) & set(known)
    rest = ["".join(word for word in part if word not in same) for part in (said, known)]
    if same and any(rest) and ratio(*rest) < REST:
        return 0.0                   # "Nachttisch Anna" is not "Nachttisch Lukas"
    return max(ratio("".join(said), "".join(known)), ratio(letters(spoken), letters(title)))


def ratio(one: str, other: str) -> float:
    matcher = SequenceMatcher(None, one, other)
    return matcher.ratio() if matcher.real_quick_ratio() >= REST and matcher.quick_ratio() >= REST else 0.0


class HeardNames:
    """Also a question for a confirmation, see Conversation.confirmations."""
    question = "Meinst du"
    declined = "In Ordnung."

    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.clock = time.monotonic
        self.open: dict[str, tuple[str, str, float]] = {}        # device -> entity, operation and end of the question

    # Which device is meant

    def released(self, pod: str, domains: frozenset[str] = READ_DOMAINS) -> list[Named]:
        """Everything that everybody at a device may hear of, also if it cannot be reached at the moment."""
        origin, found = self.c.verify_origin(pod), []
        for entity in er.async_get(self.c.hass).entities.values():
            if (entity.domain not in domains or entity.disabled_by or not self.c.hass.states.get(entity.entity_id)
                    or not self.m.personal_reminders.conditions.readable_at(pod, entity.entity_id)):
                continue
            near = self.c.clear_area(entity.entity_id) == origin
            titles = {plain(variant) for title in self.m.scope.titles(entity) for variant in (title, MARK.sub("", title))}
            found.extend(Named(entity.entity_id, title, near) for title in sorted(titles) if title)
        return found

    def meant(self, spoken: str, released: list[Named]) -> tuple[list[Named], bool]:
        """Entities with the name that was said, or else with the one that resembles it most, and whether it is exactly this name."""
        wanted = "".join(split(spoken))
        if not wanted:
            return [], False
        if exact := [named for named in released if "".join(split(named.title)) == wanted]:
            return self.sorted(exact), True
        ranked: dict[str, float] = {}                            # name -> resemblance
        for named in released:
            name = letters(named.title)
            if name not in ranked:
                ranked[name] = resemblance(spoken, named.title)
        best = sorted(ranked, key=lambda name: -ranked[name])[:2]
        if not best or len(best) > 1 and ranked[best[0]] - ranked[best[1]] < AHEAD:
            return [], False
        found = self.sorted([named for named in released if letters(named.title) == best[0]])
        return (found, False) if ranked[best[0]] >= self.enough(wanted, best[0], found) else ([], False)

    @staticmethod
    def sorted(found: list[Named]) -> list[Named]:
        """Those in the own room first, and what can be switched before its sensors."""
        def place(named: Named) -> tuple:
            domain = named.entity_id.partition(".")[0]
            return not named.near, FIRST.index(domain) if domain in FIRST else len(FIRST), named.entity_id
        return sorted(found, key=place)

    def enough(self, wanted: str, name: str, found: list[Named]) -> float:
        if min(len(wanted), len(name)) < LONG_ENOUGH:
            return ALIKE
        if any(named.near for named in found):
            return SAME_ROOM
        return ONCE if len({self.c.clear_area(named.entity_id) for named in found}) == 1 else ALIKE

    def hint(self, pod: str) -> str | None:
        """Name that resembles a part of the sentence the language model works on, if no name was said exactly."""
        if (sentence := self.m.scope.sentence(pod)) is None:
            return None
        if len(said := split(sentence)) > LONGEST:
            return None
        released = self.released(pod)
        whole = set(said)
        if any(set(title) <= whole for named in released if (title := split(named.title)) and not kind_only(title)):
            return None
        best: tuple[float, str] = (0.0, "")
        for first in range(len(said)):
            for last in range(first + 1, min(first + MOST_WORDS, len(said)) + 1):
                spoken = " ".join(said[first:last])
                if len(letters(spoken)) < LONG_ENOUGH or {said[first], said[last - 1]} & NO_NAME or kind_only(said[first:last]):
                    continue
                found, _ = self.meant(spoken, released)
                if found:
                    best = max(best, (resemblance(spoken, found[0].title), found[0].title))
        return best[1] or None

    # Switching after a yes

    def answer(self, pod: str, text: str) -> str | None:
        """Question before something with a misheard name is switched, or the reason why it cannot be reached."""
        if (command := lamp_command(text)) is None or kind_only(command[1]):
            return None
        operation, spoken = command
        found, exact = self.meant(" ".join(spoken), self.released(pod, SWITCHED))
        found = [named for named in found if not self.m.meanings.is_done(named.entity_id, operation)]
        # If several have this name in different places, the language model asks.
        if not found or not found[0].near and len({named.entity_id for named in found}) > 1:
            return None
        if all(self.c.hass.states.get(named.entity_id).state == "unavailable" for named in found):
            return refusal(found[0].title, "unavailable")
        # What has exactly this name is switched as usual.
        if exact or not self.c.permitted(pod, found[0].entity_id):
            return None
        self.open[pod] = found[0].entity_id, operation, self.clock() + CONFIRM_WITHIN
        return f"{self.question} {found[0].title}?"

    def pending(self, pod: str | None) -> bool:
        return pod in self.open and self.open[pod][2] > self.clock()

    def discard(self, pod: str) -> None:
        self.open.pop(pod, None)

    async def confirm(self, pod: str) -> str:
        """The permission is checked again; an error says why nothing was switched."""
        entity_id, operation, _ = self.open.pop(pod)
        try:
            await self.c.command(pod, entity_id, operation)
        except Denied as err:
            state = self.c.hass.states.get(entity_id)
            return refusal(plain(state.name) if state else "Das Gerät", err)
        return CONFIRMED
