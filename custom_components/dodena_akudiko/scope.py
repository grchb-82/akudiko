"""Which rooms a spoken request is about, while the language model works on it.

A question may be about the whole house. A command counts for the named rooms, for a floor or for the
whole house if that is said. Without one only the room of the asked device counts, beyond it devices that
clearly exist only once in the house, and shortly afterwards the room of the sentence before.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from difflib import get_close_matches
from functools import lru_cache
import re
import time

from homeassistant.helpers import area_registry as ar, entity_registry as er

from .const import READ_DOMAINS
from .places import ALIKE, HERE, SHORTEST, Places, plain
from .policy import Denied
from .sentences import is_question

FOLLOW_UP = 60.0     # seconds in which "yes" or "and off again" belong to the sentence before
LONGEST_ANSWER, LONGEST_TALK = 6, 600     # words, letters
# Things that belong to the house and not to a room
HOUSEHOLD = frozenset({"todo", "scene"})
# Sentences that go on with the one before: "und jetzt wieder aus", "mach es heller", "dreh sie auf 21 Grad"
GOES_ON = re.compile(r"(?:und|dann|auch|noch ?mal|wieder|dort|dasselbe|das gleiche)\b")
SMALL = (r"(?:akudiko|computer|bitte|auch|jetzt|wieder|mal|etwas|ein|bisschen|wenig|noch|doch|an|aus|ab|heller|dunkler|lauter|leiser|wärmer|"
         r"kälter|höher|niedriger|hoch|runter|auf|zu|stopp|um|\d+|prozent|grad|machen|schalten|stellen)")
ABOUT_IT = re.compile(r"(?:akudiko |computer |bitte )*(?:mach|schalt|stell|dreh|fahr|dimm|regel|regle|stopp)\w* (?:es|sie|ihn|das|die|den)"
                      rf"(?: {SMALL})*")
# Things that every room can have. Such a word never points to one single device.
COMMON = re.compile(
    r"(?:decken|steh|tisch|wand|nacht)?(?:licht\w*|lampe\w*|leuchte\w*|beleuchtung)|thermostat\w*|heizung\w*|heizkörper\w*|"
    r"\w*temperatur\w*|grad|warm\w*|kalt\w*|hei(?:ß|ss)\w*|wärm\w*|kält\w*|luftfeucht\w*|feucht\w*|steckdose\w*|schalter\w*|"
    r"sensor\w*|fenster\w*|tür\w*|rollo\w*|rollladen\w*|jalousie\w*|gerät\w*|status|batterie\w*|akku\w*|leistung|"
    r"verbrauch|energie|programm\w*|modus|raum|zimmer|aktuell\w*|home|assistant|akudiko|computer")
# Words of a command that resemble the names of devices, for example "schalte" and "Schalter"
VERBS = re.compile(r"(?:(?:an|aus|ein|ab|um)?(?:schalt|mach|stell|dreh)|fahr|setz|aktivier|öffn|schlie(?:ß|ss)|dimm|regel|start|stopp|zeig)\w{0,3}")
# Kinds of lamps: several rooms can have one, but the word says which one in a room
KIND = re.compile(r"(?:decken|steh|tisch|wand|nacht)(?:lampe|leuchte|licht)\w*")
# Different words for the same appliance
SAME = ({"geschirrspüler", "spülmaschine", "geschirrspülmaschine", "geschirrspueler", "spuelmaschine", "dishwasher"},
        {"waschmaschine", "washer"}, {"trockner", "wäschetrockner", "dryer"}, {"kühlschrank", "fridge"},
        {"fernseher", "fernsehgerät", "tv"}, {"kaffeemaschine", "kaffeevollautomat"},
        {"staubsauger", "saugroboter", "staubsaugerroboter"}, {"backofen", "ofen", "oven"}, {"auto", "wagen"})
# Parts that may follow the name of a room in one word, e.g. Küchenlicht
JOINED = (r"(?:n|en|s)?(?:licht\w*|lampe\w*|leuchte\w*|beleuchtung|thermostat|heizung|heizkörper|temperatur|steckdose\w*|"
          r"schalter|fenster|tür|rollo\w*|jalousie)?")
MIN_WORD = 4


@lru_cache(maxsize=8192)
def name_words(name: str) -> frozenset[str]:
    return frozenset(plain(name).replace("-", " ").split())


def same(word: str, name: str) -> bool:
    """Equal, a genitive, a plural, the same appliance or the beginning of a longer word."""
    if word in (name, f"{name}s") or any(word in group and name in group for group in SAME):
        return True
    return len(name) > MIN_WORD and (word.startswith(name) and len(word) - len(name) <= 2
                                     or name.startswith(word) and len(word) > MIN_WORD)


def akin(word: str, other: str) -> bool:
    """The same word in singular and plural, whichever of them was said."""
    return word == other or min(len(word), len(other)) > 2 and (
        any(word in group and other in group for group in SAME)
        or word.startswith(other) and len(word) - len(other) <= 2 and len(other) >= MIN_WORD
        or other.startswith(word) and len(other) - len(word) <= 2 and len(word) >= MIN_WORD)


def goes_on(sentence: str) -> bool:
    """Whether a sentence is only complete together with the one before."""
    return not HERE.search(sentence) and bool(GOES_ON.match(sentence) or ABOUT_IT.fullmatch(sentence))


def is_answer(sentence: str) -> bool:
    """Whether a short sentence can only be the answer to a question, for example "die in der Küche"."""
    return len(sentence.split()) <= LONGEST_ANSWER and not VERBS.match(sentence) and not is_question(sentence)


@dataclass(frozen=True)
class Talk:
    """The last sentence at a device, together with the answer."""
    at: float
    text: str
    rooms: frozenset[str] = frozenset()
    devices: frozenset[str] = frozenset()
    asked: bool = False       # AKUDIKO answered with a question


@dataclass
class Request:
    sentence: str
    answer: str = ""                                           # what was said after a question of AKUDIKO
    agreed: bool = False                                       # and it was a clear yes
    question: bool = False
    before: Talk | None = None                                 # the sentence that this one goes on with
    devices_wanted: bool = True
    listed: bool = False                                       # the model has looked at the released entities
    found: tuple[set[str], set[str]] | None = None             # rooms and single devices
    elsewhere: dict[str, str] = field(default_factory=dict)    # devices with such a name in several other rooms -> area


class Scope:
    def __init__(self, management):
        self.c = management.c
        self.clock = time.monotonic
        self.places = Places(self.c)
        self.requests: dict[str, Request] = {}            # device -> request the model works on
        self.last: dict[str, Talk] = {}

    def recent(self, pod: str) -> Talk | None:
        talk = self.last.get(pod)
        return talk if talk and self.clock() - talk.at <= FOLLOW_UP else None

    def begin(self, pod: str, text: str, confirmation: bool) -> None:
        before, sentence = self.recent(pod), plain(text)
        if before and (confirmation or before.asked and is_answer(sentence)):
            # The answer to a question is only complete together with it.
            self.requests[pod] = Request(f"{sentence} {before.text}", sentence, confirmation)
        else:
            self.requests[pod] = Request(sentence, question=is_question(text), before=before if before and goes_on(sentence) else None)

    def end(self, pod: str, answer: str | None) -> None:
        if (request := self.requests.get(pod)) is not None:
            if request.found is None:
                # No tool has asked for the devices, and searching for them takes time.
                request.devices_wanted = False
            try:
                rooms, devices = self.understood(pod)
            except Denied:
                rooms, devices = set(), set()
            self.last[pod] = Talk(self.clock(), f"{request.sentence} {plain(answer or '')}"[:LONGEST_TALK], frozenset(rooms), frozenset(devices),
                                  (answer or "").rstrip().endswith("?"))
            del self.requests[pod]

    def note(self, pod: str, text: str, answer: str) -> None:
        """Remember a sentence that needed no language model."""
        self.begin(pod, text, False)
        self.end(pod, answer)

    def understood(self, pod: str) -> tuple[set[str], set[str]] | None:
        """Rooms and single devices of the request; None without a known sentence, e.g. of another agent."""
        if (request := self.requests.get(pod)) is None:
            return None
        if request.found is None:
            # A room in the answer is the one that is meant, whatever was offered.
            named = request.answer and self.named(pod, request.answer) or self.named(pod, request.sentence)
            if request.answer and not request.agreed and not self.named(pod, request.answer):
                # Perhaps the question was ignored, and this is something new.
                named.add(self.c.verify_origin(pod))
            devices = self.single(request) if request.devices_wanted else set()
            if not named and request.before:
                named, devices = set(request.before.rooms), devices | request.before.devices
            request.found = named or {self.c.verify_origin(pod)}, devices
        return request.found

    def named(self, pod: str, sentence: str) -> set[str]:
        """Areas that a sentence names; empty if there is none."""
        found, rest = self.without_rooms(sentence)
        if wide := self.places.wide(pod, rest):
            found |= wide[0]
        if not found and (misheard := self.places.misheard(sentence)):
            found.add(misheard)
        if HERE.search(sentence) and not wide:
            found.add(self.c.verify_origin(pod))
        return found

    def without_rooms(self, sentence: str) -> tuple[set[str], str]:
        """Areas whose names are in a sentence, and the sentence without them."""
        found, rest = set(), sentence
        # The longest name first, so "Bad Eltern" is not taken for "Bad".
        areas = [(plain(name), area.id) for area in ar.async_get(self.c.hass).async_list_areas()
                 for name in {area.name, *area.aliases}]
        for name, area_id in sorted(areas, key=lambda pair: -len(pair[0])):
            if name:
                rest, hits = re.subn(rf"(?<![\w-]){re.escape(name)}{JOINED}(?![\w-])", " ", rest)
                if hits:
                    found.add(area_id)
        return found, " ".join(rest.split())

    def rooms_before(self, pod: str, text: str) -> set[str]:
        """Rooms of the sentence before, if this one goes on with it."""
        before = self.recent(pod)
        return set(before.rooms) if before and goes_on(plain(text)) else set()

    def room_allowed(self, pod: str, area: str) -> bool:
        found = self.understood(pod)
        return found is None or area in found[0]

    def mentions(self, pod: str, *names: str | None) -> bool:
        """Whether one of the names was really said."""
        request = self.requests.get(pod)
        return request is None or any(name and plain(name) in request.sentence for name in names)

    def names(self, entity) -> frozenset[str]:
        """Words in the name and the aliases of an entity."""
        return name_words(" ".join(self.titles(entity)))

    def sentence(self, pod: str) -> str | None:
        """What the language model works on, together with the question before; None without a request."""
        request = self.requests.get(pod)
        return request.sentence if request else None

    def titles(self, entity) -> list[str]:
        """Name of an entity and its aliases."""
        state = self.c.hass.states.get(entity.entity_id)
        return [state.name if state else "", *(alias for alias in entity.aliases or () if isinstance(alias, str))]

    def single(self, request: Request) -> set[str]:
        """Entities that the request names and that exist in one single other room."""
        spoken = {word for part in request.sentence.split() for word in part.split("-")
                  if len(word) >= MIN_WORD or word == "tv"}
        spoken = {word for word in spoken if not VERBS.fullmatch(word)}
        spoken = {word for word in spoken if not COMMON.fullmatch(word) or KIND.fullmatch(word)}
        entities = [(entity.entity_id, area, self.names(entity)) for entity in er.async_get(self.c.hass).entities.values()
                    if entity.domain in READ_DOMAINS and not entity.disabled_by
                    and (area := self.c.clear_area(entity.entity_id) or self.c.without_room(entity.entity_id))] if spoken else []
        result, known = set(), {name for _, _, names in entities for name in names}
        for word in spoken:
            meant = {name for name in known if same(word, name)}
            if not meant and len(word) >= SHORTEST:
                # Slightly misheard
                meant = set(get_close_matches(word, known, 1, ALIKE))
            hits = [(entity_id, area) for entity_id, area, names in entities if meant & names]
            if len({area for _, area in hits}) == 1 and not KIND.fullmatch(word):
                result.update(entity_id for entity_id, _ in hits)
            else:
                request.elsewhere |= dict(hits)
        return result

    def allows(self, pod: str, entity_id: str, area: str | None, write: bool = True) -> bool:
        """Reading is possible in the whole house; what is private is decided elsewhere."""
        found = self.understood(pod)
        return (found is None or not write or area in found[0] or entity_id in found[1]
                or entity_id.partition(".")[0] in HOUSEHOLD)

    def looked(self, pod: str) -> None:
        """The model gets the list of the released entities."""
        if request := self.requests.get(pod):
            request.listed = True

    def overlooked(self, pod: str) -> bool:
        """Whether the model has answered without having seen this list."""
        request = self.requests.get(pod)
        return request is not None and not request.listed

    def whole_house(self, pod: str) -> bool:
        """Whether the list for the model shall contain the values of all rooms."""
        request = self.requests.get(pod)
        return request is not None and request.question

    def spoken(self, pod: str, name: str) -> bool:
        """Whether a word of a name was said."""
        request = self.requests.get(pod)
        return request is not None and any(same(word, part) for word in request.sentence.split() if len(word) >= MIN_WORD
                                           for part in plain(name).split())

    def elsewhere(self, pod: str) -> dict[str, str]:
        """Devices in other rooms that may be meant: the user has to say which one."""
        found = self.understood(pod)
        return {} if found is None else {entity_id: area for entity_id, area in self.requests[pod].elsewhere.items()
                                         if area not in found[0] and entity_id not in found[1]}

    def hint(self, pod: str) -> str | None:
        """What the model has to know about the list."""
        if (found := self.understood(pod)) is None:
            return None
        areas = ar.async_get(self.c.hass)
        names = ", ".join(sorted(area.name for area_id in found[0] if (area := areas.async_get_area(area_id))))
        if self.whole_house(pod):
            return (f"The question is presumably about {names}. Entities of other rooms are marked with other_room; use them if the "
                    "question is about the whole house, about another room or about something that is not in this room.")
        return (f"Listed is what can be controlled now: {names} and devices that exist once in the house. If the wanted device is "
                "only under other_rooms, ask which one is meant and name the room, for example 'Meinst du die Stehlampe im Büro?'. "
                "If it is nowhere, say in one short sentence that you do not know it.")
