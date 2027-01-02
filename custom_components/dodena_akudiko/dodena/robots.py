"""What the cleaning robots are doing, from the plan that DODENA KATHARCH publishes for its dashboard card.

The plan names the robot of every running room and the candidates and the reason of every waiting one.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import re

from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from ..sentences import words
from .values import listing, moment, plain, spoken_day, stable_key

PLAN = "cleaning_plan"
# Activities of a room in the plan. What the robot has reported as done is not mentioned any more.
CLEANING, STATION, REVIEW = "cleaning", "station", "review"
WAITS_FOR_ROBOT = {"active", "station", "interrupting"}
SHORTEST_NAME = 3                # letters of a word in the name of a robot
ROBOT = {"roboter", "saugroboter", "staubsaugerroboter", "putzroboter", "wischroboter", "reinigungsroboter"}
ORDER = r"(?:(?:reinigungs|putz|saug|wisch)-?)?auftr[aä]ge?n?"
WHERE = re.compile(r"wo\b")
DOING = re.compile(rf"\b(?:{ORDER}|macht|tut|treibt|reinigt|putzt|saugt|wischt|arbeitet|fertig|unterwegs|beschäftigt|dran)\b")
WAITING = re.compile(rf"\b(?:räume?|zimmer|{ORDER})\b.*\b(?:warten|wartet|vorgemerkt|offen|offene|anstehen|an|dran|"
                     rf"(?:noch )?(?:gereinigt|geputzt|gesaugt|gewischt))\b|\b(?:offene|wartende|vorgemerkte)n? (?:räume|{ORDER})\b")
CLEANING_MATTER = re.compile(r"reinig|geputzt|gesaugt|gewischt|robot|putz|saug|wisch|wartende|warten\b")
# "Welcher Raum ...?" without a robot: what it asks is the first of these that fits.
ROOM = re.compile(r"\bwelche[mnrs]? (?:r[aä]ume?|zimmer)\b")
LAST, NEXT, OPEN, NOW = "last", "next", "open", "now"
ROOM_TOPICS = (
    (LAST, re.compile(r"\b(?:zuletzt|letzte[mnrs]?)\b")),
    (NEXT, re.compile(r"\b(?:nächste[mnrs]?|danach|gleich|soll|sollen|anstehen|steh(?:t|en)\b.*\ban)\b")),
    (OPEN, re.compile(r"\b(?:noch|muss|müssen|wartet|warten|vorgemerkt|offen)\b")),
    (NOW, re.compile(r"\b(?:wird|werden|gerade|aktuell|momentan|derzeit|dran)\b")),
)
ROOM_FILL = frozenset("zuletzt letzte letzter letztes letzten letztem wurde wurden worden zum welchem nächstem".split())
# Word of the question -> which of the last times it is about
DONE = {"gesaugt": "last_vacuum", "gewischt": "last_mop"}
# Every other word means that the sentence is about something else.
FILL = frozenset("was welche welchen welcher welches wer wie wo wohin ist sind hat haben gibt es der die das den dem ein eine einen gerade aktuell "
                 "aktuelle aktueller aktuellen momentan derzeit im in von vom für bei denn eigentlich noch heute schon und raum räume räumen zimmer "
                 "steht stehen steckt an auf zu tun als nächstes nächste nächster nächsten muss müssen soll sollen werden wird warten wartet vorgemerkt offen "
                 "offene offenen wartende anstehen gereinigt geputzt gesaugt gewischt reinigen putzen saugen wischen ich wir du mir uns sag sage "
                 "weisst dran bin am gleich danach".split())


@dataclass(frozen=True)
class Robot:
    entity_id: str
    name: str


@dataclass(frozen=True)
class Room:
    name: str
    activity: str | None
    robot: str | None                # that cleans it now
    candidates: frozenset[str]       # robots that could clean it
    waiting: bool
    reason: str
    times: dict[str, datetime | None] = field(default_factory=dict)      # last cleanings, and when the next one is due


class Robots:
    def __init__(self, source):
        self.source = source

    def plan(self) -> tuple[list[Robot], list[Room]] | None:
        """Robots and rooms, or None if KATHARCH offers no plan."""
        hass = self.source.hass
        for entity in er.async_get(hass).entities.values():
            if entity.platform == self.source.domain and entity.domain == "sensor" and stable_key(entity) == PLAN:
                state = hass.states.get(entity.entity_id)
                if state and isinstance(state.attributes.get("rooms"), list):
                    return self.robots(state.attributes), [room(row) for row in state.attributes["rooms"] if isinstance(row, dict)]
        return None

    @staticmethod
    def robots(attributes) -> list[Robot]:
        rows = attributes.get("robot_health")
        return [Robot(str(row["robot"]), plain(row.get("label") or row["robot"], 40))
                for row in (rows if isinstance(rows, list) else []) if isinstance(row, dict) and row.get("robot")]

    def answer(self, text: str) -> str | None:
        """Answer to a question about a robot or the waiting rooms, or None if it is about something else."""
        sentence = words(text)
        about_rooms = ROOM.search(sentence) is not None and CLEANING_MATTER.search(sentence) is not None
        if not (about_rooms or WHERE.match(sentence) or DOING.search(sentence) or WAITING.search(sentence)) or (plan := self.plan()) is None:
            return None
        robots, rooms = plan
        asked, rest = meant(sentence, robots)
        if not (FILL | ROOM_FILL if about_rooms and not asked else FILL).issuperset(word for word in rest if not re.fullmatch(ORDER, word) and not DOING.fullmatch(word)):
            return None
        if asked:
            told = self.place if WHERE.match(sentence) else self.job
            return " ".join(told(robot, robots, rooms) for robot in asked)
        if about_rooms:
            return self.of_rooms(sentence, rooms)
        if WAITING.search(sentence) and CLEANING_MATTER.search(sentence):
            return waiting_rooms([room for room in rooms if room.waiting]) or "Es wartet kein Raum auf die Reinigung."
        return None

    @staticmethod
    def of_rooms(sentence: str, rooms: list[Room]) -> str | None:
        """Which room was, is or will be cleaned."""
        topic = next((topic for topic, pattern in ROOM_TOPICS if pattern.search(sentence)), None)
        waiting = waiting_rooms([room for room in rooms if room.waiting])
        if topic == LAST:
            return last_room(sentence, rooms)
        if topic == NEXT:
            ahead = [room.name for room in rooms if room.activity in WAITS_FOR_ROBOT]
            told = [f"Als Nächstes {'folgt' if len(ahead) == 1 else 'folgen'} {listing(ahead)}." if ahead else "", waiting]
            return " ".join(filter(None, told)) or next_due(rooms)
        if topic == OPEN:
            return waiting or "Es wartet kein Raum auf die Reinigung."
        if topic == NOW:
            cleaning = [room.name for room in rooms if room.activity == CLEANING]
            return f"Gerade {'wird' if len(cleaning) == 1 else 'werden'} {in_words(cleaning, 'der Raum')} gereinigt." if cleaning else (
                "Gerade wird kein Raum gereinigt.")
        return None

    def facts(self) -> list[dict]:
        """The same for the language model."""
        if (plan := self.plan()) is None:
            return []
        robots, rooms = plan
        return [{"name": f"Auftrag von {robot.name}", "value": self.job(robot, robots, rooms)} for robot in robots]

    def place(self, robot: Robot, _robots: list[Robot], rooms: list[Room]) -> str:
        own = [room for room in rooms if room.robot == robot.entity_id]
        if cleaning := [room.name for room in own if room.activity == CLEANING]:
            return f"{robot.name} ist im Raum {listing(cleaning, 'oder')} und reinigt dort."
        state = self.source.hass.states.get(robot.entity_id)
        if any(room.activity == STATION for room in own) or state and state.state == "docked":
            return f"{robot.name} ist an der Station."
        if state and state.state == "returning":
            return f"{robot.name} ist auf dem Weg zur Station."
        return f"Wo {robot.name} gerade ist, ist nicht bekannt."

    def job(self, robot: Robot, robots: list[Robot], rooms: list[Room]) -> str:
        own = [room for room in rooms if room.robot == robot.entity_id]
        cleaning = [room.name for room in own if room.activity == CLEANING]
        ahead = [room.name for room in own if room.activity in WAITS_FOR_ROBOT]
        review = [room.name for room in own if room.activity == REVIEW]
        if cleaning:
            told = [f"{robot.name} reinigt gerade {in_words(cleaning)}."]
            if ahead:
                told.append(f"Danach {'folgt' if len(ahead) == 1 else 'folgen'} {listing(ahead)}.")
        elif ahead:
            told = [f"{robot.name} hat gerade den Auftrag, {in_words(ahead)} zu reinigen."]
            if any(room.activity == STATION for room in own):
                told.append("Im Moment ist die Station dran.")
        elif any(room.activity and room.activity != REVIEW for room in own):
            told = [f"{robot.name} schließt gerade den letzten Auftrag ab."]
        else:
            told = [f"{robot.name} hat gerade keinen Auftrag."]
        if review:
            told.append(f"Der letzte Auftrag für {in_words(review)} muss geprüft werden.")
        waiting = [room for room in rooms if room.waiting and robot.entity_id in room.candidates]
        sure = [room for room in waiting if len(room.candidates) == 1 or len(robots) == 1]
        told += [waiting_rooms(sure), waiting_rooms([room for room in waiting if room not in sure], "Noch keinem Roboter zugeteilt")]
        return " ".join(sentence for sentence in told if sentence)


def room(row: dict) -> Room:
    assignment, candidates = row.get("activity_assignment"), row.get("map_assignments")
    activity = row.get("activity")
    return Room(plain(row.get("name") or "", 40), activity, assignment.get("vacuum") if isinstance(assignment, dict) else None,
                frozenset(str(item["vacuum"]) for item in (candidates if isinstance(candidates, list) else [])
                          if isinstance(item, dict) and item.get("vacuum")),
                bool(row.get("pending")) and not activity, plain(row.get("queue_message") or ""),
                {key: dt_util.parse_datetime(str(row.get(key) or "")) for key in ("last_cleaning", "last_vacuum", "last_mop")}
                | {"due": None if row.get("paused") else dt_util.parse_datetime(str(row.get("due") or ""))})


def meant(sentence: str, robots: list[Robot]) -> tuple[list[Robot], list[str]]:
    """Robots that are named, and the other words. "Der Saugroboter" means all of them."""
    spoken = sentence.split()
    others = [word for word in spoken if word not in ROBOT]
    names = {robot: {word for word in words(robot.name).split() if len(word) >= SHORTEST_NAME and word not in ROBOT} for robot in robots}
    # A word that several robots have in their names, for example the brand, names none of them.
    own = {robot: {word for word in found if sum(word in other for other in names.values()) == 1} for robot, found in names.items()}
    named = [robot for robot in robots if any(word.removesuffix("s") in own[robot] or word in own[robot] for word in others)]
    rest = [word for word in others if not any(word in names[robot] or word.removesuffix("s") in names[robot] for robot in named)]
    return named or (robots if len(others) < len(spoken) else []), rest


def last_room(sentence: str, rooms: list[Room]) -> str:
    """The room that was cleaned, vacuumed or mopped last."""
    done = next((word for word in DONE if word in sentence), "gereinigt")
    keys = [DONE[done]] if done in DONE else ["last_cleaning", *DONE.values()]
    known = [(stamp, room.name) for room in rooms for key in keys if (stamp := room.times.get(key))]
    if not known:
        return "Dazu ist noch keine Reinigung bekannt."
    stamp, name = max(known)
    return f"Zuletzt wurde der Raum {name} {done}, {moment(stamp)}."


def next_due(rooms: list[Room]) -> str:
    """Nothing waits: the room whose cleaning is due first."""
    known = [(stamp, room.name) for room in rooms if not room.activity and (stamp := room.times.get("due"))]
    if not known:
        return "Es wartet kein Raum auf die Reinigung."
    stamp, name = min(known)
    day = dt_util.as_local(stamp).date()
    return f"Es wartet kein Raum. Als Nächstes ist der Raum {name} {f'{spoken_day(day)} ' if day >= dt_util.now().date() else ''}fällig."


def in_words(names: list[str], one: str = "den Raum") -> str:
    return f"{one if len(names) == 1 else 'die Räume'} {listing(names)}"


def waiting_rooms(rooms: list[Room], begin: str = "Vorgemerkt") -> str:
    """For example "Vorgemerkt: Bad und Flur. Wartet auf Türöffnung."; rooms with the same reason belong together."""
    reasons: dict[str, list[str]] = {}
    for waiting in rooms:
        reasons.setdefault(waiting.reason, []).append(waiting.name)
    return " ".join(f"{begin}: {listing(names)}.{f' {reason.rstrip('.')}.' if reason else ''}" for reason, names in reasons.items())
