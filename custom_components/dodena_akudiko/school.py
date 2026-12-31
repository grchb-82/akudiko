"""Lessons of the children, and which of them are cancelled.

MATHEMARCH knows the calendar with the timetable of every child. The integration behind this calendar
tells more than its titles: WebUntis hides cancelled lessons there, Schulmanager marks them. For other
calendars the title has to say it. A lesson that is replaced by another one at the same time is not
cancelled. If a timetable cannot be read, nothing is claimed.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import logging
import re
import time

from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .dodena.values import listing, plain, same_name
from .family_calendar import local, midnight, spoken_time
from .sentences import words

_LOGGER = logging.getLogger(__name__)
PATIENCE = 15                           # seconds; WebUntis may have to log in first
KEPT = 300.0                            # seconds in which a timetable is not read again
BREAK = timedelta(minutes=30)           # longest one within a double lesson
MATHEMARCH = "mathemarch"
CANCELLED = re.compile(r"\b(?:entf[aä]ll\w*|ausfall|ausgefallen|fällt aus|abgesagt|cancel?led)\b|[❌🚫✖]|^x (?=\S)", re.IGNORECASE)
UNNAMED = "Eine Stunde"
# "Fällt heute was aus?", "Welche Stunden entfallen morgen bei Lukas?"
ABOUT = re.compile(r"\b(?:fällt|fallen)\b.*\baus\b|\bentf(?:ällt|allen)\b|\b(?:ausfall|ausfälle)\b|\bausgefallen\b")
FILL = frozenset("fällt fallen aus entfällt entfallen ausfall ausfälle ausgefallen ist sind hat haben gibt es heute morgen was etwas eine ein "
                 "stunde stunden schule unterricht unterrichtsstunden schulstunde schulstunden bei von für den die der kindern kinder mir uns "
                 "irgendwas irgendetwas welche in an im denn eigentlich stundenplan mein meine nichts noch dem".split())


@dataclass(frozen=True, order=True)
class Lesson:
    start: datetime
    end: datetime
    subject: str
    cancelled: bool = False


@dataclass(frozen=True)
class Changes:
    """What is different on a day because of cancelled lessons."""
    dropped: tuple[Lesson, ...] = ()        # a double lesson counts once
    everything: bool = False
    begins: datetime | None = None          # only if this is later than planned
    ends: datetime | None = None            # only if this is earlier than planned


def changes(lessons: list[Lesson]) -> Changes:
    active = sorted(lesson for lesson in lessons if not lesson.cancelled)
    gone = sorted(lesson for lesson in lessons if lesson.cancelled
                  and not any(other.start < lesson.end and other.end > lesson.start for other in active))
    if not gone:
        return Changes()
    dropped: list[Lesson] = []
    for lesson in gone:
        if dropped and dropped[-1].subject == lesson.subject and lesson.start - dropped[-1].end <= BREAK:
            dropped[-1] = Lesson(dropped[-1].start, max(dropped[-1].end, lesson.end), lesson.subject, True)
        else:
            dropped.append(lesson)
    if not active:
        return Changes(tuple(dropped), True)
    begins, ends = active[0].start, max(lesson.end for lesson in active)
    return Changes(tuple(dropped), False, begins if gone[0].start < begins else None, ends if gone[-1].end > ends else None)


def for_child(found: Changes, day: str) -> str:
    """All cancelled lessons, for the child itself or in the answer to a question."""
    if found.everything:
        return f"{day[:1].upper()}{day[1:]} fällt der ganze Unterricht aus."
    if not found.dropped:
        return ""
    lessons = listing([f"{lesson.subject} um {spoken_time(lesson.start)}" for lesson in found.dropped])
    parts = [f"{lessons} {'fallen' if len(found.dropped) > 1 else 'fällt'} {day} aus."]
    if found.begins:
        parts.append(f"Die Schule beginnt erst um {spoken_time(found.begins)}.")
    if found.ends:
        parts.append(f"Schluss ist schon um {spoken_time(found.ends)}.")
    return " ".join(parts)


def for_parents(name: str, found: Changes) -> str:
    """Only what changes the day: a later beginning or an earlier end."""
    if found.everything:
        return f"Bei {name} fällt heute der ganze Unterricht aus."
    parts = [f"erst um {spoken_time(found.begins)} Schule"] if found.begins else []
    if found.ends:
        parts.append(f"schon um {spoken_time(found.ends)} aus")
    return f"{name} hat heute {' und '.join(parts)}." if parts else ""


class School:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.clock = time.monotonic
        self.read: dict[tuple[str, date], tuple[float, list[Lesson] | None]] = {}

    def children(self) -> list[str]:
        """Children that MATHEMARCH knows, if it may be asked."""
        return list(self.m.learning.children()) if MATHEMARCH in self.m.dodena.available() else []

    def timetables(self) -> dict[str, str]:
        """Child -> calendar with its timetable, as set up in MATHEMARCH."""
        profiles = self.m.learning.tasks.profiles() if MATHEMARCH in self.m.dodena.available() else {}
        return {name: profile["timetable"] for name, profile in profiles.items() if profile.get("timetable")}

    async def changes(self, child: str, day: date) -> Changes | None:
        """None if the timetable cannot be read."""
        lessons = await self.lessons(child, day)
        return None if lessons is None else changes(lessons)

    async def over(self, child: str, day: date) -> datetime | None:
        """End of the last lesson of a day."""
        return max((lesson.end for lesson in await self.lessons(child, day) or () if not lesson.cancelled), default=None)

    async def lessons(self, child: str, day: date) -> list[Lesson] | None:
        calendar = self.timetables().get(child)
        if calendar is None:
            return None
        now, key = self.clock(), (calendar, day)
        self.read = {known: value for known, value in self.read.items() if now - value[0] < KEPT}
        if key not in self.read:
            self.read[key] = now, await self.load(calendar, day)
        return self.read[key][1]

    async def load(self, calendar: str, day: date) -> list[Lesson] | None:
        entity = er.async_get(self.c.hass).async_get(calendar)
        reader = {"webuntis": self.webuntis, "schulmanager": self.schulmanager,
                  "schulmanager_online": self.schulmanager}.get(entity.platform if entity else "")
        for read in filter(None, (reader, self.calendar)):
            try:
                async with asyncio.timeout(PATIENCE):
                    if (found := await read(entity or calendar, day)) is not None:
                        return sorted(found)
            except Exception as err:  # other integrations raise errors of their own libraries
                _LOGGER.warning("A timetable could not be read: %s", type(err).__name__)
        return None

    async def ask(self, domain: str, service: str, data: dict) -> dict:
        return await self.c.hass.services.async_call(domain, service, data, blocking=True, return_response=True) or {}

    async def webuntis(self, entity, day: date) -> list[Lesson] | None:
        """Integration "WebUntis" from HACS."""
        if not entity.device_id or not self.c.hass.services.has_service("webuntis", "get_timetable"):
            return None
        answer = await self.ask("webuntis", "get_timetable", {
            "device_id": entity.device_id, "start": day.isoformat(), "end": day.isoformat(),
            "apply_filter": True, "show_cancelled": True, "compact_result": False})
        found = []
        for row in answer["lessons"]:
            subject = next(iter(row.get("subjects") or ()), {})
            found.append(self.lesson(row["start"], row["end"], subject.get("long_name") or subject.get("name"), row.get("code") == "cancelled"))
        return found

    async def schulmanager(self, entity, day: date) -> list[Lesson] | None:
        """Both integrations for Schulmanager Online from HACS; they answer in the same form."""
        if not self.c.hass.services.has_service(entity.platform, "get_schedule"):
            return None
        answer = await self.ask(entity.platform, "get_schedule", {"config_entry_id": entity.config_entry_id})
        students = [student for student in answer["students"] if student.get("config_entry_id") in (None, entity.config_entry_id)]
        # The unique ID of the calendar contains that of the child.
        parts = entity.unique_id.split("_")
        own = [student for student in students if str(student["student_id"]) in parts] or (students if len(students) == 1 else [])
        if len(own) != 1 or own[0]["status"] != "ok":
            return None
        planned = next((row for row in own[0]["days"] if row["date"] == day.isoformat() and row.get("loaded", True)), None)
        if planned is None:
            return None
        return [self.lesson(row["start"], row["end"], row.get("subject_label") or row.get("subject_full") or row.get("subject"),
                            row["status"] == "cancelled")
                for row in planned["lessons"] if row.get("kind") != "event" and row.get("start") and row.get("end")]

    async def calendar(self, entity, day: date) -> list[Lesson] | None:
        """Any other calendar: the title says whether a lesson is cancelled."""
        calendar = entity if isinstance(entity, str) else entity.entity_id
        answer = await self.ask("calendar", "get_events", {
            "entity_id": calendar, "start_date_time": midnight(day), "end_date_time": midnight(day + timedelta(days=1))})
        found = []
        for event in answer[calendar]["events"]:
            title = str(event.get("summary") or "")
            if not local(str(event["start"]))[1]:         # holidays and the like last for whole days
                found.append(self.lesson(event["start"], event["end"], CANCELLED.sub(" ", title), bool(CANCELLED.search(title.strip()))))
        return found

    @staticmethod
    def lesson(start: object, end: object, subject: object, cancelled: bool) -> Lesson:
        # Room and teacher follow after a dash.
        name = plain(re.split(r" [–|-] ", str(subject or "").strip(" :–-"))[0], 40).strip(" :–-")
        return Lesson(local(str(start))[0], local(str(end))[0], name or UNNAMED, cancelled)

    # Questions

    async def answer(self, pod: str, text: str) -> str | None:
        """Which lessons are cancelled; None if the sentence is about something else."""
        sentence, timetables = words(text), self.timetables()
        if not timetables or not ABOUT.search(sentence):
            return None
        spoken = sentence.split()
        named = [child for child in timetables if any(same_name(word, child) or same_name(word.removesuffix("s"), child) for word in spoken)]
        firsts = {part for child in timetables for word in child.casefold().split() for part in (word, f"{word}s")}
        if not all(word in FILL or word in firsts for word in spoken):
            return None
        self.c.verify_origin(pod)
        if not named and (person := self.m.codes.person_at(pod)) and (own := self.child_of(person)):
            named = [own]
        tomorrow = "morgen" in spoken
        day, when = dt_util.now().date() + timedelta(days=tomorrow), "morgen" if tomorrow else "heute"
        parts, unread, children = [], [], named or list(timetables)
        for child, found in zip(children, await asyncio.gather(*(self.changes(child, day) for child in children))):
            name = plain(child).split()[0]
            if found is None:
                unread.append(name)
            elif sentence_for := for_child(found, when):
                parts.append(sentence_for if len(children) == 1 else f"{name}: {sentence_for}")
        if unread:
            parts.append(f"Den Stundenplan von {listing(unread)} kann ich gerade nicht lesen.")
        return " ".join(parts) or f"{when.capitalize()} fällt nichts aus."

    def child_of(self, person: str) -> str | None:
        """Name in MATHEMARCH of a person, if it is one of the children."""
        state = self.c.hass.states.get(person)
        first = state.name.split()[:1] if state else []
        return next((child for child in self.children() if first and same_name(first[0], child)), None)
