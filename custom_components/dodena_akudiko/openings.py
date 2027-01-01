"""Doors, windows and motion: "Ist die Haustür auf?", "Welche Fenster sind offen?", "Wann war heute Bewegung im Flur?".

The language model often takes the wrong sensor for such a question, for example a door contact for a motion.
Only what everybody at the asked device may hear is used.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
import re

from homeassistant.core import State
from homeassistant.helpers import area_registry as ar, entity_registry as er
from homeassistant.util import dt as dt_util

from .dodena.values import MISSING, listing, moment, plain
from .policy import Denied
from .refusal import Refusal
from .scope import akin
from .sentences import LONGEST, is_question, words

DOOR, WINDOW, MOTION = "door", "window", "motion"
CLASSES = {DOOR: {"door", "garage_door", "opening"}, WINDOW: {"window"}, MOTION: {"motion", "occupancy", "presence", "moving"}}
COVERS = {"garage", "gate", "door"}
NOUNS = {DOOR: re.compile(r"(?:tür(?:e|en)?|tor(?:e|en)?)"), WINDOW: re.compile(r"fenstern?")}
# Without a device class the name has to begin like this.
NAMED = {DOOR: re.compile(r"(?:door|türe?|tor)\b"), WINDOW: re.compile(r"(?:window|wndw|fenster)\b")}
TECHNICAL = re.compile(r"(?:door|window|wndw|motn|prsn|motion|presence|occupancy|contact|kontakt|türkontakt|fensterkontakt|sensor|türsensor|"
                       r"fenstersensor|bewegungsmelder|bewegung|präsenz|belegung|anwesenheit|opening|öffnung|\d+|status|zustand)")
OPEN = r"(?:auf|offen|geöffnet|aufgemacht|aufgegangen)"
SHUT = r"(?:zu|geschlossen|zugemacht)"
STATE = re.compile(rf"\b(?:(?P<open>{OPEN})|(?P<shut>{SHUT}))$")
LAST = re.compile(r"\b(?:das letzte(?: mal)?|zum letzten(?: mal)?|zuletzt|als letztes|heute)\b")
MOVED = re.compile(r"\b(?:bewegung(?:en)?|bewegt)\b")
# "Wann geht die Haustür auf?" and "Warum ..." ask for something else.
OTHER_MATTER = re.compile(r"\b(?:warum|wieso|weshalb|wie lange|wie oft|morgen|gestern|vorgestern|woche|bescheid|erinner\w*|geht|gehen|mache?|machen|muss|"
                          r"müssen|soll|sollen|kann|kannst|darf|rollos?|rollladen|jalousien?|licht|lampen?|ventil\w*|laden|geschäft|markt|praxis|"
                          r"restaurant|\w*aufgaben?|vokabeln?|heizung)\b")
ASKED = re.compile(r"(?:ist|sind|war|waren|steht|stehen|gibt|gab|welche|hat|was ist|wann (?:war|waren|wurde|wurden|ist|stand|hat|gab))\b")
FILL = frozenset("ist sind war waren steht stehen stand wurde wurden gibt gab hat es der die das den dem des ein eine einen einem einer im in am an "
                 "vom von beim bei noch gerade jetzt denn eigentlich irgendwo irgendwelche irgendein irgendeine alle allen welche welches welcher wann "
                 "das letzte mal zum letzten zuletzt als letztes heute hier bitte schon mal und oder was sich jemand etwas wieder richtig ganz zur "
                 "unser unsere unserer unserem mein meine haus hause".split())
LOOK_BACK = timedelta(days=30)
MOST = 8                     # names in one answer


@dataclass(frozen=True)
class Asked:
    kind: str | None           # DOOR, WINDOW or MOTION; None for something that is called by its name only
    names: tuple[str, ...]     # what is left of the sentence
    last: bool = False         # when it was open the last time, or moved
    shut: bool = False         # asked whether it is shut
    all: bool = False          # "Sind alle Fenster zu?"


@dataclass(frozen=True)
class Sensor:
    entity_id: str
    kind: str
    name: str                  # without technical words
    known: frozenset[str]      # words by which it can be called
    state: State

    @property
    def open(self) -> bool | None:
        return None if self.state.state in MISSING else self.state.state in ("on", "open", "opening", "closing")


def opening_question(text: str) -> Asked | None:
    """What a sentence asks about doors, windows or motion, or None."""
    sentence = words(text).replace("-", " ")
    if len(text) > LONGEST or not is_question(text) or OTHER_MATTER.search(sentence) or not ASKED.match(sentence):
        return None
    motion, last = MOVED.search(sentence), sentence.startswith("wann")
    state = STATE.search(sentence) or (re.search(rf"\b(?P<open>{OPEN})\b(?P<shut>)", sentence) if last else None)
    if not motion and (state is None or last and not (LAST.search(sentence) or sentence.startswith(("wann wurde", "wann ist")))):
        return None
    rest = sentence if motion else f"{sentence[:state.start()]} {sentence[state.end():]}"
    spoken = [word for word in MOVED.sub(" ", rest).split() if word not in FILL]
    kinds = [kind for kind, noun in NOUNS.items() if any(noun.fullmatch(word) for word in spoken)]
    names = tuple(word for word in spoken if not any(noun.fullmatch(word) for noun in NOUNS.values()))
    if motion:
        return Asked(MOTION, names, last=last or "heute" in sentence.split())
    if not names and not kinds:
        return None
    return Asked(kinds[0] if len(kinds) == 1 else None, names, last, bool(state["shut"]), bool(re.search(r"\balle\b", sentence)))


class Openings:
    def __init__(self, management):
        self.m = management
        self.c = management.c

    def sensors(self, pod: str) -> list[Sensor]:
        """Released contacts and motion detectors, as far as everybody at the device may hear of them."""
        found, areas = [], ar.async_get(self.c.hass)
        for entity in er.async_get(self.c.hass).entities.values():
            if entity.domain not in ("binary_sensor", "cover") or entity.disabled_by:
                continue
            state = self.c.hass.states.get(entity.entity_id)
            kind = self.kind(state) if state else None
            if kind is None or not self.m.personal_reminders.conditions.readable_at(pod, entity.entity_id):
                continue
            area = areas.async_get_area(self.c.clear_area(entity.entity_id) or "")
            titles = self.m.scope.titles(entity)
            names = [name for title in titles if (name := self.tidy(title))]
            room = plain(area.name) if area else ""
            noun = {DOOR: "Tür", WINDOW: "Fenster"}.get(kind, "")
            name = names[-1] if names else " ".join((noun, room)).strip() or plain(titles[0])
            if room and name.casefold() == room.casefold():
                name = f"{noun} {name}".strip()
            known = {word for title in (*titles, room, *(area.aliases if area else ())) for word in words(title).replace("-", " ").split()}
            found.append(Sensor(entity.entity_id, kind, name, frozenset(known), state))
        return found

    @staticmethod
    def kind(state: State) -> str | None:
        device_class, name = state.attributes.get("device_class"), words(state.name)
        if state.domain == "cover":
            return DOOR if device_class in COVERS else None
        if device_class:
            return next((kind for kind, classes in CLASSES.items() if device_class in classes), None)
        return next((kind for kind, pattern in NAMED.items() if pattern.match(name)), None)

    @staticmethod
    def tidy(title: str) -> str:
        """ "Door 02 Haustüre Contact" becomes "Haustüre"."""
        return " ".join(word for word in plain(title).split() if not TECHNICAL.fullmatch(word.casefold()))

    def meant(self, pod: str, asked: Asked) -> list[Sensor]:
        """Sensors with every spoken name in their own names or in the name of their room."""
        def called(sensor: Sensor) -> bool:
            return all(any(akin(part, known) for known in sensor.known for part in (word, re.sub(r"(?<=\w{4})(?:türe?|fenster)$", "", word)))
                       for word in asked.names)
        kinds = {asked.kind} if asked.kind else {DOOR, WINDOW}
        return [sensor for sensor in self.sensors(pod) if sensor.kind in kinds and called(sensor)]

    async def answer(self, pod: str, text: str) -> str | None:
        """Answer in a sentence, or None if the question is about something else."""
        if (asked := opening_question(text)) is None:
            return None
        self.c.verify_origin(pod)
        if asked.kind == MOTION:
            return await self.motion(pod, asked)
        found = self.meant(pod, asked)
        if not found:
            return None
        if asked.last:
            return " ".join([await self.last_open(sensor) for sensor in found[:MOST]])
        if len(found) == 1 and asked.names and not asked.all:
            return await self.one(found[0], asked.shut)
        return self.several(found, asked, text)

    async def one(self, sensor: Sensor, shut: bool) -> str:
        """For example "Ja. Haustüre: offen, seit heute um 15:22 Uhr."."""
        if sensor.open is None:
            return f"{sensor.name}: Das ist gerade nicht bekannt."
        since = await self.m.meanings.since(sensor.state)
        return (f"{'Ja' if sensor.open != shut else 'Nein'}. {sensor.name}: {'offen' if sensor.open else 'geschlossen'}"
                f"{f', seit {moment(since)}' if since else ''}.")

    def several(self, found: list[Sensor], asked: Asked, text: str) -> str:
        """Names of what is open, or of what is shut if "Welche sind zu?" was asked."""
        which = words(text).startswith("welche")
        shown = sorted({sensor.name for sensor in found if sensor.open is (not asked.shut if which else True)})
        missing = sorted({sensor.name for sensor in found if sensor.open is None})
        what = {DOOR: "Türen", WINDOW: "Fenster"}.get(asked.kind, "Türen und Fenster")
        if len(missing) == len({sensor.name for sensor in found}) and not shown:
            return f"{what}: Das ist gerade nicht bekannt."
        unknown = f" Nicht erreichbar: {listing(missing[:MOST])}." if missing else ""
        if not shown:
            state = "offen" if which and asked.shut else "zu"
            start = "" if which else "Ja, " if asked.shut else "Nein, "
            everything = f"alle {what} sind {state}" if not missing else f"alle anderen {what} sind {state}"
            return f"{start}{everything if start else everything[0].upper() + everything[1:]}.{unknown}"
        more = f" und {len(shown) - MOST} weitere" if len(shown) > MOST else ""
        start = "" if which else "Nein. " if asked.shut else "Ja. "
        return f"{start}{'Geschlossen' if which and asked.shut else 'Offen'}: {listing(shown[:MOST]) if not more else ', '.join(shown[:MOST]) + more}.{unknown}"

    # The past

    async def times(self, sensor: Sensor, since) -> list:
        """When a contact was opened or a motion began, the latest last."""
        rows = await self.m.history.states(sensor.entity_id, since, dt_util.utcnow())
        found, before = [], None
        for row in rows:
            if row.state in MISSING:
                continue
            active = row.state in ("on", "open", "opening")
            # The first row only says what was valid at the beginning.
            if active and before is False:
                found.append(row.last_changed)
            before = active
        return found

    async def last_open(self, sensor: Sensor) -> str:
        if sensor.open:
            since = await self.m.meanings.since(sensor.state)
            return f"{sensor.name}: gerade offen{f', seit {moment(since)}' if since else ''}."
        if not self.m.history.available():
            return f"{sensor.name}: Frühere Werte zeichnet Home Assistant nicht auf."
        times = await self.times(sensor, dt_util.utcnow() - LOOK_BACK)
        return f"{sensor.name}: zuletzt geöffnet {moment(times[-1])}." if times else f"{sensor.name}: In letzter Zeit war nichts offen."

    async def motion(self, pod: str, asked: Asked) -> str | Refusal:
        """Motion in the named room, or in the room of the device."""
        areas, room = ar.async_get(self.c.hass), " ".join(asked.names)
        try:
            area = self.c.area_by_name(room) if room else self.c.verify_origin(pod)
        except Denied:
            area = None
        found = [sensor for sensor in self.sensors(pod) if sensor.kind == MOTION and self.c.clear_area(sensor.entity_id) == area] if area else []
        found = found or (self.meant(pod, asked) if room else [])
        name = areas.async_get_area(area).name if area else room.title()
        if not found:
            return Refusal(f"Für {plain(name)} ist kein Bewegungsmelder freigegeben.", "KEIN MELDER")
        if any(sensor.open for sensor in found) and not asked.last:
            return f"Ja. {plain(name)}: gerade Bewegung."
        if not self.m.history.available():
            return f"{plain(name)}: gerade keine Bewegung."
        times = sorted([at for sensor in found for at in await self.times(sensor, dt_util.as_utc(dt_util.start_of_local_day()))])
        now = "gerade Bewegung" if any(sensor.open for sensor in found) else "gerade keine Bewegung"
        if not times:
            return f"{plain(name)}: {now}, heute bisher keine aufgezeichnet." if now.endswith("keine Bewegung") else f"{plain(name)}: {now}."
        count = f", heute {len(times)}-mal" if len(times) > 1 else ""
        return f"{plain(name)}: {now}, zuletzt {moment(times[-1])}{count}."
