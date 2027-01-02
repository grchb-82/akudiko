"""DODENA MATHEMARCH and DODENA phase6: what the children have to learn.

Grades, levels of knowledge and personal feedback are never read: everybody in the room can listen.
"""
from __future__ import annotations

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
import logging
import re

from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from ..const import CONFIRMED
from ..policy import Denied
from ..refusal import Refusal
from .source import Source
from .values import Value, amount, facts, installed, listing, number, plain, same_name, spoken_day, words


_LOGGER = logging.getLogger(__name__)
PLAN_ACTION = "plan_now"
WAIT = 8    # seconds; a longer planning goes on in the background
RUNNING = "Die Lernplanung läuft. Das dauert etwas länger."
# Reason given by MATHEMARCH -> what could not be read
SOURCES = {"timetable_source_failed": "Der Stundenplan", "exam_source_failed": "Der Prüfungskalender",
           "homework_source_failed": "Die Liste der Hausaufgaben", "personal_todo_source_failed": "Die Aufgabenliste"}
# Words after which a name follows in a question, and those that name nobody.
NAMED = re.compile(r"\b(?:bei|für|von|hat|muss|soll) (?:der |die |dem |den )?(\w+)")
NOBODY = {"uns", "heute", "noch", "es", "allen", "kindern", "kinder", "beiden", "wir", "man", "jeder", "die", "offene", "offenen",
          "lernaufgaben", "hausaufgaben", "aufgaben", "vokabeln", "denn", "alles", "schule", "mathemarch", "ich", "mir", "mich"}
MYSELF = re.compile(r"\b(?:ich|meine?n?|(?:bei|für|von) (?:mir|mich))\b")
NO_CARDS = "MATHEMARCH nennt keine Vokabeln. Bitte dort die Zuordnung zu phase6 prüfen."
MAX_COLLECTIONS = 3        # named in one spoken answer
MAX_TASKS = 4
INCOMPLETE = "Die Vokabeln kann ich gerade nicht vollständig abfragen."


@dataclass(frozen=True)
class Vocabulary:
    """Cards that MATHEMARCH reports as open today, within the daily limit of every collection."""
    collections: tuple[tuple[str, int, int], ...] = ()       # title, cards and minutes, most cards first
    minutes: int = 0             # for all open cards
    planned: int = 0             # for the part assigned to today's plan
    done: int = 0                # minutes practiced today
    complete: bool | None = None       # None if MATHEMARCH says nothing about it
    as_of: datetime | None = None      # when phase6 was asked; None for older versions of MATHEMARCH
    ready: bool = True                 # whether the plan of today is made; before that nothing is open yet
    recommended: int = 0               # what phase6 would like to have repeated today
    books: tuple[dict, ...] = ()       # all books with subject, pace and what was learned today

    @property
    def cards(self) -> int:
        return sum(cards for _, cards, _ in self.collections)

    def spoken(self) -> str:
        """For example "50 in English G Access 4, 5 in möbius und 2 weitere"."""
        named = [f"{'eine' if cards == 1 else cards} in {title}" for title, cards, _ in self.collections[:MAX_COLLECTIONS]]
        if others := sum(cards for _, cards, _ in self.collections[MAX_COLLECTIONS:]):
            named.append(f"{'eine' if others == 1 else others} weitere")
        return listing(named)

    def sentence(self, child: str = "") -> str:
        """The open cards; without a name it continues a sentence about the same child."""
        size = "eine Vokabel" if self.cards == 1 else f"{self.cards} Vokabeln"
        length = f", etwa {amount(self.minutes, 'min', 0)}" if self.minutes else ""
        return (f"{f'Bei {child}' if child else 'Dazu'} {'ist' if self.cards == 1 else 'sind'} noch {size} offen{length}: "
                f"{self.spoken()}.")


def as_of(vocabularies: Iterable[Vocabulary]) -> str | None:
    """How old the open cards are that an answer names; None if it names none."""
    times = [cards.as_of for cards in vocabularies if cards.cards and cards.as_of]
    return f"Stand {dt_util.as_local(min(times)):%H:%M} Uhr." if times else None


def books(attributes) -> tuple[dict, ...]:
    """Books that MATHEMARCH names, with harmless values only."""
    rows, found = attributes.get("vocabulary_books"), []
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict):
            learned, seconds, pace = (max(0.0, number(row.get(key)) or 0.0) for key in ("learned_today", "seconds_today", "seconds_per_card"))
            found.append({"title": plain(row.get("title") or "Vokabeln"), "subject": plain(row.get("subject") or ""), "learned_today": round(learned),
                          "seconds_today": round(seconds), "seconds_per_card": pace, "last_practiced": row.get("last_practiced")})
    return tuple(found)


def vocabulary(attributes) -> Vocabulary:
    """Read from the sensor of the planned study time; older versions of MATHEMARCH do not name the open cards."""
    def count(value) -> int:
        return max(0, round(number(value) or 0))

    rows = attributes.get("vocabulary")
    found = [(plain(row.get("title") or "Vokabeln", 40), count(row.get("open", row.get("cards"))),
              count(row.get("open_minutes", row.get("minutes"))))
             for row in (rows if isinstance(rows, list) else []) if isinstance(row, dict)]
    return Vocabulary(tuple(sorted((row for row in found if row[1]), key=lambda row: -row[1])),
                      count(attributes.get("vocabulary_open_minutes", attributes.get("vocabulary_minutes"))),
                      count(attributes.get("vocabulary_minutes")), count(attributes.get("vocabulary_completed_minutes")),
                      attributes.get("vocabulary_complete"),
                      dt_util.parse_datetime(str(attributes.get("vocabulary_as_of") or "")),
                      attributes.get("vocabulary_planned") is not False, count(attributes.get("vocabulary_recommended")), books(attributes))


class Children(Source):
    """Every device of these integrations stands for one child."""

    def names(self) -> list[str]:
        """Children to be known even if they have no values."""
        return []

    def children(self, pod: str, name: str | None) -> dict[str, list[Value]]:
        """Values of all children, or of the named one; "ich" is the person with the closest beacon."""
        found: dict[str, list[Value]] = {child: [] for child in self.names()}
        for value in self.values():
            if plain(value.device):
                found.setdefault(value.device, []).append(value)
        if name is None:
            return found
        if name == "ich":
            label = self.m.crew.closest(pod)
            name = (self.m.presence.person_name(label) or label).split()[0] if label else ""
        return {child: rows for child, rows in found.items() if same_name(name, child)}


class Mathemarch(Children):
    key = "mathemarch"
    title = "DODENA MATHEMARCH"
    topics = ("learning plan of the children: learning time today, open tasks and vocabulary still open today (answer with still_open_today), next study "
              "session, next exams")
    domain = "dodena_learning_manager"
    keys = ("planned_study", "learning_budget", "completed_study", "open_study_tasks", "homework_effort",
            "next_study_session", "next_plan")

    def exams(self, rows: list[Value]) -> list[tuple]:
        """Coming exams with date and subject; other details of the exams stay unread."""
        today, found = dt_util.now().date(), set()
        for value in rows:
            if value.key == "next_study_session":
                for exam in value.state.attributes.get("exams") or []:
                    day = dt_util.parse_date(str(exam.get("exam_date") or "")[:10])
                    if day and day >= today:
                        found.add((day, plain(exam.get("subject") or "Prüfung", 40)))
        return sorted(found)

    def names(self) -> list[str]:
        """Also children without a plan so far: their vocabulary is already known."""
        return list(self.m.learning.children())

    def vocabulary(self, child: str) -> Vocabulary:
        return self.m.learning.cards(self.m.learning.children().get(child, {}))

    async def read(self, about: str | None = None) -> dict:
        # The number of open tasks does not contain the vocabulary; the sentences do.
        result = {"facts": facts([value for value in self.values() if value.key != "open_study_tasks"], about)}
        children = self.children("", None)
        result["still_open_today"] = await self.still_open("", None)
        result["exams"] = [{"child": plain(child), "subject": subject, "day": spoken_day(day)}
                           for child, rows in children.items() for day, subject in self.exams(rows)]
        # The cards are part of what has to be learned today.
        result["open_vocabulary"] = [{"child": plain(child), "collection": title, "cards": cards, "minutes": minutes}
                                     for child in children for title, cards, minutes in self.vocabulary(child).collections]
        return result

    async def study(self, pod: str, name: str) -> str | None:
        """What one child has to learn today."""
        children = self.children(pod, name)
        if len(children) != 1:
            return None
        (child, rows), = children.items()
        first = plain(child).split()[0]
        known = {value.key: number(value.state.state) for value in rows}
        planned, done, tasks = known.get("planned_study"), known.get("completed_study"), known.get("open_study_tasks")
        if planned is None:
            planned = known.get("learning_budget")
        cards = self.vocabulary(child)
        parts = []
        if planned or planned is not None and not cards.cards:
            parts.append(f"{first} soll heute {amount(planned, 'min', 0)} lernen"
                         + (f", davon sind {amount(done, 'min', 0)} geschafft." if done else "."))
        if tasks:
            parts.append("Eine Aufgabe ist noch offen." if tasks == 1 else f"{amount(tasks, None, 0)} Aufgaben sind noch offen.")
        if cards.cards:
            parts += filter(None, (cards.sentence("" if parts else first), as_of([cards])))
        elif cards.complete is False:
            parts.append(INCOMPLETE)
        if exams := self.exams(rows):
            day, subject = exams[0]
            parts.append(f"Die nächste Prüfung ist {subject} {spoken_day(day)}.")
        return " ".join(parts) or f"Für {first} liegt heute kein Lernplan vor."

    planning: asyncio.Task | None = None

    as_of = staticmethod(as_of)

    @staticmethod
    def not_ready(first: str, cards: Vocabulary) -> str:
        """Before the plan of the day is made."""
        more = f" phase6 empfiehlt {cards.recommended} Vokabeln." if cards.recommended > 1 else ""
        return f"Der Lernplan für {first} steht heute noch nicht fest.{more}"

    def nothing_known(self, first: str) -> str:
        return NO_CARDS if installed(self.hass, Phase6.domain) else f"Für {first} kennt MATHEMARCH keine Vokabeln."

    async def plan(self, pod: str, name: str | None) -> str:
        """Let MATHEMARCH plan the learning now, for one child or for all children."""
        self.c.verify_origin(pod)
        if not self.hass.services.has_service(self.domain, PLAN_ACTION):
            raise Denied("learning plan not available")
        profiles = self.m.learning.tasks.profiles()
        children = list(self.children(pod, name)) if name else []
        if name and (len(children) != 1 or children[0] not in profiles):
            return Refusal("Dieses Kind kennt MATHEMARCH nicht.", "UNBEKANNT")
        if self.planning and not self.planning.done():
            return RUNNING
        # The released integration is the permission; the voice request has no administrator.
        self.planning = self.hass.async_create_task(self.hass.services.async_call(
            self.domain, PLAN_ACTION, {"child": profiles[children[0]]["id"]} if name else {},
            blocking=True, return_response=True, context=Context()))
        done, _ = await asyncio.wait({self.planning}, timeout=WAIT)
        if not done:
            self.planning.add_done_callback(self.planned)
            return RUNNING
        return self.planned(self.planning)

    def planned(self, task: asyncio.Task) -> str:
        """Outcome of a planning; a planning is never aborted halfway."""
        failed = Refusal("Die Lernplanung ist fehlgeschlagen.", "PLANUNG GESTÖRT")
        if task.cancelled():
            return failed
        if err := task.exception():
            _LOGGER.warning("MATHEMARCH could not plan: %s", err if isinstance(err, HomeAssistantError) else type(err).__name__)
            return failed
        problems = [row for row in (task.result() or {}).get("children", []) if row.get("status") != "ok"]
        if not problems:
            return CONFIRMED
        _LOGGER.warning("MATHEMARCH could not plan for %s children", len(problems))
        names = {profile["id"]: plain(child).split()[0] for child, profile in self.m.learning.tasks.profiles().items()}
        parts = []
        for row in problems:
            source = SOURCES.get(row.get("reason"))
            parts.append(f"Die Lernplanung für {names.get(row.get('child'), 'ein Kind')} ist fehlgeschlagen."
                         + (f" {source} ist nicht erreichbar." if source else ""))
        return Refusal(" ".join(parts), "PLANUNG GESTÖRT")

    async def finished(self, pod: str, child: str) -> str | None:
        """ "Ist Anna fertig?" """
        return await self.about(pod, "still_open", f"ist {child} fertig", "done") if self.children(pod, child) else None

    async def about(self, pod: str, question: str, sentence: str, wanted: str | None = None) -> str | None:
        """Answer a freely worded question; None if it is about somebody who is no child.

        "wanted" is "open" or "done" if the answer has to begin with yes or no.
        """
        spoken = set(words(sentence))
        named = [first for child in self.children(pod, None)
                 if {first := plain(child).split()[0].casefold(), f"{first}s"} & spoken]
        if not named and any(name not in NOBODY for name in NAMED.findall(sentence)):
            return None
        names = named or (["ich"] if MYSELF.search(sentence) else [None])
        answer = " ".join([answer for name in names if (answer := await getattr(self, question)(pod, name))]) or None
        if answer is None or wanted is None:
            return answer
        children = [child for name in names for child in self.children(pod, name)]
        found = [await self.has_open(child, question) for child in children]
        if not children or None in found and True not in found:
            return answer                   # nobody can say yes or no
        return f"{'Ja' if (True in found) == (wanted == 'open') else 'Nein'}. {answer}"

    async def has_open(self, child: str, question: str) -> bool | None:
        """Whether a child still has something to do; None if that cannot be read."""
        cards = self.vocabulary(child)
        tasks = await self.m.learning.tasks.spoken(self.m.learning.tasks.lists().get(child)) if question == "still_open" else []
        if tasks or cards.cards:
            return True
        return None if tasks is None or cards.complete is False or not cards.ready else False

    async def still_open(self, pod: str, name: str | None) -> str | None:
        """Tasks and vocabulary that one child or every child still has to do."""
        lists, children = self.m.learning.tasks.lists(), self.children(pod, name)
        answers = [await self.open_work(child, lists.get(child)) for child in children]
        if age := as_of(map(self.vocabulary, children)):
            answers.append(age)
        if answers and self.without_cards():
            answers.append(NO_CARDS)
        return " ".join(answers) or None

    def without_cards(self) -> bool:
        """phase6 is there, but MATHEMARCH says nothing about the vocabulary of any child."""
        return installed(self.hass, Phase6.domain) and all(
            self.vocabulary(child).complete is None and not self.vocabulary(child).cards for child in self.names())

    async def open_work(self, child: str, to_do: str | None) -> str:
        first, cards = plain(child).split()[0], self.vocabulary(child)
        tasks = await self.m.learning.tasks.spoken(to_do)
        parts = []
        if tasks:
            named = tasks[:MAX_TASKS] + ([f"{len(tasks) - MAX_TASKS} weitere"] if len(tasks) > MAX_TASKS else [])
            parts.append(f"Bei {first} ist noch eine Aufgabe offen: {tasks[0]}." if len(tasks) == 1 else
                         f"Bei {first} sind noch {len(tasks)} Aufgaben offen: {listing(named)}.")
        elif tasks is None:
            parts.append(f"Die Aufgabenliste von {first} kann ich gerade nicht lesen.")
        if cards.cards:
            parts.append(cards.sentence("" if tasks else first))
        if cards.complete is False:
            parts.append(INCOMPLETE)
        elif not cards.ready:
            parts.append(self.not_ready(first, cards))
        return " ".join(parts) or f"Bei {first} ist nichts mehr offen."

    async def open_cards(self, pod: str, name: str | None) -> str | None:
        """Open vocabulary of one child or of every child; None if MATHEMARCH knows nothing about it."""
        parts, children = [], self.children(pod, name)
        for child in children:
            first, cards = plain(child).split()[0], self.vocabulary(child)
            if cards.cards:
                parts.append(cards.sentence(first))
            elif cards.complete and not cards.ready:
                parts.append(self.not_ready(first, cards))
            elif cards.complete:
                parts.append(f"Bei {first} sind heute keine Vokabeln mehr offen.")
            elif cards.complete is False:
                parts.append(f"Die Vokabeln von {first} kann ich gerade nicht vollständig abfragen.")
        if age := as_of(map(self.vocabulary, children)):
            parts.append(age)
        return " ".join(parts) or None


class Phase6(Children):
    """Only what was practiced: the goals of the children are in MATHEMARCH, so numbers of cards come from there."""
    key = "phase6"
    title = "DODENA phase6"
    topics = ("vocabulary practice of the children: minutes, practice days, last practice; how many cards are open or due "
              "is answered by mathemarch")
    domain = "dodena_phase6"
    keys = ("regular_today", "minutes_today", "last_practiced", "practice_days", "weekly_minutes")
