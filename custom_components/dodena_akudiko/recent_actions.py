"""What was switched and asked last at each device, for "Was hast du als letztes geschaltet?".

This is kept in memory only: a few entries of every device for some hours. An answer with personal
values, or a request that needs a code, leaves nothing behind.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import re
import time

from .dodena.values import duration, listing, plain, spoken_number
from .light_settings import LightSetting
from .sentences import is_question, words

KEPT, KEEP = 20, 12 * 3600.0       # sentences of a device, seconds
MOST = 3                           # sentences in an answer about several
LONGEST = 200                      # letters of a question
MANY = 3                           # names in one entry
SWITCHED, ASKED = "switched", "asked"
NOTHING = {SWITCHED: "Hier habe ich in letzter Zeit nichts geschaltet.", ASKED: "Hier wurde ich in letzter Zeit nichts gefragt."}

LAST = r"(?:als letztes|zuletzt|das letzte mal|gerade eben|eben|gerade|soeben|vorhin)"
FILL = r"(?:alles|denn|hier|so|noch|eigentlich)"
I = r"(?:habe? ich|haben wir)"
QUESTIONS = {
    SWITCHED: tuple(re.compile(pattern) for pattern in (
        # Was hast du (hier) als letztes (alles) geschaltet?
        rf"was (?:hast du|{I}|wurde)(?: {FILL})* {LAST}(?: {FILL})* "
        r"(?:(?P<state>ein|an|aus)?(?:geschaltet|gemacht|gestellt)|gesteuert|geändert|verändert|getan)",
        r"was (?:war|waren) (?:deine?|die) letzten? (?:schaltung(?:en)?|aktion(?:en)?)")),
    ASKED: tuple(re.compile(pattern) for pattern in (
        # Was habe ich (dich) als letztes gefragt?
        rf"was {I}(?: dich)?(?: {FILL})* {LAST}(?: {FILL})* gefragt",
        r"was (?:war|waren) (?:meine?|die) letzten? fragen?")),
}
SEVERAL = re.compile(r"\b(?:alles|waren)\b")

# Operation -> what has happened; what is set to a value has none here.
DONE = {"turn_on": "eingeschaltet", "turn_off": "ausgeschaltet", "open": "geöffnet", "close": "geschlossen", "stop": "angehalten",
        "play": "gestartet", "pause": "angehalten", "next": "weitergeschaltet", "previous": "zurückgeschaltet",
        "louder": "lauter gestellt", "quieter": "leiser gestellt"}
UNITS = {"set_temperature": " Grad", "set_position": " Prozent", "set_volume": " Prozent", "set_speed": " Prozent"}


@dataclass(frozen=True)
class Wanted:
    """Question about the past sentences at a device."""
    kind: str
    several: bool = False
    only: str = ""            # end of an entry, for example "ausgeschaltet"


def recent_question(text: str) -> Wanted | None:
    sentence = words(text)
    for kind, patterns in QUESTIONS.items():
        for pattern in patterns:
            if match := pattern.fullmatch(sentence):
                state = match.groupdict().get("state")
                only = DONE["turn_off" if state == "aus" else "turn_on"] if state else ""
                return Wanted(kind, bool(SEVERAL.search(sentence)), only)
    return None


def outcome(operation: str, value: object = None) -> str:
    """For example "eingeschaltet" or "auf 21 Grad gestellt"."""
    if isinstance(value, LightSetting):
        if value.change:
            return "heller gestellt" if value.change > 0 else "dunkler gestellt"
        parts = ([f"{value.brightness} Prozent"] if value.brightness is not None else []) + (
            [f"{value.kelvin} Kelvin"] if value.kelvin else [value.color] if value.color else [])
        return f"auf {listing(parts)} gestellt"
    if operation in DONE:
        return DONE[operation]
    if value is None:
        return "verstellt"
    number = isinstance(value, (int, float)) and not isinstance(value, bool)
    return f"auf {spoken_number(value) if number else plain(value)}{UNITS.get(operation, '')} gestellt"


@dataclass
class Sentence:
    at: float
    question: str = ""                                    # empty for a command
    switched: list[str] = field(default_factory=list)     # for example "Stehlampe eingeschaltet"


class RecentActions:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.clock = time.monotonic
        self.open: dict[str, Sentence] = {}               # device -> sentence that is being answered
        self.kept: dict[str, deque[Sentence]] = {}

    def begin(self, pod: str, text: str) -> None:
        about_this = recent_question(text) is not None
        self.open[pod] = Sentence(self.clock(), text.strip()[:LONGEST] if is_question(text) and not about_this else "")

    def end(self, pod: str, keep: bool) -> None:
        """The sentence is answered; it is kept unless its answer was only for one person."""
        sentence = self.open.pop(pod, None)
        if sentence and keep and (sentence.question or sentence.switched):
            self.kept.setdefault(pod, deque(maxlen=KEPT)).append(sentence)

    def switched(self, pod: str, entity_ids: list[str], operation: str, value: object = None) -> None:
        """Something was carried out. Touching the display does not belong to a sentence and is left out."""
        entity_ids = [entity_id for entity_id in entity_ids if not self.closed(pod, entity_id)]
        if (sentence := self.open.get(pod)) is None or not entity_ids:
            return
        states = [self.c.hass.states.get(entity_id) for entity_id in entity_ids]
        names, domain = [plain(state.name) for state in states if state], entity_ids[0].partition(".")[0]
        what = f"{len(names)} {'Rollos' if domain == 'cover' else 'Lampen'}" if len(names) > MANY else listing(names)
        text = f"{what} {'aktiviert' if domain == 'scene' else outcome(operation, value)}"
        if meaning := self.m.meanings.options.get(entity_ids[0], {}).get(operation.removeprefix("turn_")):
            text = f"{what}: {plain(meaning)}"
        if text not in sentence.switched:
            sentence.switched.append(text)

    def closed(self, pod: str, entity_id: str) -> bool:
        """Whether something is in the private quarters of somebody else, which the next person must not hear of."""
        area, options = self.c.clear_area(entity_id), self.c.options
        return area in options.get("private_areas", []) and area != options.get("pods", {}).get(pod, {}).get("area")

    def answer(self, pod: str, wanted: Wanted) -> str:
        """The last thing, or the last few of them, the latest first."""
        self.c.verify_origin(pod)
        now, told = self.clock(), []
        for sentence in reversed(self.kept.get(pod, ())):
            minutes = (now - sentence.at) / 60
            ago = f"vor {duration(minutes)}" if minutes >= 1 else "gerade eben"
            switched = [entry for entry in sentence.switched if entry.endswith(wanted.only)]
            if now - sentence.at > KEEP:
                break
            if wanted.kind == SWITCHED and switched:
                told.append(f"{listing(switched)}, {ago}.")
            elif wanted.kind == ASKED and sentence.question:
                told.append(f"{ago[0].upper()}{ago[1:]}: {sentence.question.rstrip(' .?!')}.")
        return " ".join(told[:MOST if wanted.several else 1]) or NOTHING[wanted.kind]
