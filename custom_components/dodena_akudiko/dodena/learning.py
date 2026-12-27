"""DODENA MATHEMARCH and DODENA phase6: what the children have to learn.

Grades, levels of knowledge and personal feedback are never read: everybody in the room can listen.
"""
from __future__ import annotations

from dataclasses import dataclass

from homeassistant.util import dt as dt_util

from .source import Source
from .values import Value, amount, listing, number, plain, same_name, spoken_day


MAX_COLLECTIONS = 3        # named in one spoken answer


@dataclass(frozen=True)
class Vocabulary:
    """Cards of phase6 that MATHEMARCH has assigned for today."""
    collections: tuple[tuple[str, int, int], ...] = ()       # title, cards and minutes, most cards first
    minutes: int = 0
    done: int = 0                # minutes practiced today

    @property
    def cards(self) -> int:
        return sum(cards for _, cards, _ in self.collections)

    def spoken(self) -> str:
        """For example "50 in English G Access 4, 5 in möbius und 2 weitere"."""
        named = [f"{cards} in {title}" for title, cards, _ in self.collections[:MAX_COLLECTIONS]]
        if others := sum(cards for _, cards, _ in self.collections[MAX_COLLECTIONS:]):
            named.append(f"{others} weitere")
        return listing(named)


def vocabulary(attributes) -> Vocabulary:
    """Read from the sensor of the planned study time; older versions of MATHEMARCH do not name the cards."""
    def count(value) -> int:
        return max(0, round(number(value) or 0))

    rows = attributes.get("vocabulary")
    found = [(plain(row.get("title") or "Vokabeln", 40), count(row.get("cards")), count(row.get("minutes")))
             for row in (rows if isinstance(rows, list) else []) if isinstance(row, dict)]
    return Vocabulary(tuple(sorted((row for row in found if row[1]), key=lambda row: -row[1])),
                      count(attributes.get("vocabulary_minutes")), count(attributes.get("vocabulary_completed_minutes")))


class Children(Source):
    """Every device of these integrations stands for one child."""

    def children(self, pod: str, name: str | None) -> dict[str, list[Value]]:
        """Values of all children, or of the named one; "ich" is the person with the closest beacon."""
        found: dict[str, list[Value]] = {}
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
    topics = ("learning plan of the children: learning time today, open tasks, vocabulary cards for today, next study "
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

    @staticmethod
    def vocabulary(rows: list[Value]) -> Vocabulary:
        return next((vocabulary(value.state.attributes) for value in rows if value.key == "planned_study"), Vocabulary())

    async def read(self, about: str | None = None) -> dict:
        result = await super().read(about)
        children = self.children("", None)
        result["exams"] = [{"child": plain(child), "subject": subject, "day": spoken_day(day)}
                           for child, rows in children.items() for day, subject in self.exams(rows)]
        # The cards are part of what has to be learned today.
        result["vocabulary_today"] = [{"child": plain(child), "collection": title, "cards": cards, "minutes": minutes}
                                      for child, rows in children.items()
                                      for title, cards, minutes in self.vocabulary(rows).collections]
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
        cards = self.vocabulary(rows)
        parts = []
        if planned or planned is not None and not cards.cards:
            parts.append(f"{first} soll heute {amount(planned, 'min', 0)} lernen"
                         + (f", davon sind {amount(done, 'min', 0)} geschafft." if done else "."))
        if tasks:
            parts.append("Eine Aufgabe ist noch offen." if tasks == 1 else f"{amount(tasks, None, 0)} Aufgaben sind noch offen.")
        if cards.cards:
            size = "eine Vokabel" if cards.cards == 1 else f"{cards.cards} Vokabeln"
            work = (f"{first} soll heute noch {size} wiederholen" if not parts else
                    f"Dazu {'kommt' if cards.cards == 1 else 'kommen'} {size}")
            length = f", etwa {amount(cards.minutes, 'min', 0)}" if cards.minutes else ""
            parts.append(f"{work}{length}: {cards.spoken()}.")
        if exams := self.exams(rows):
            day, subject = exams[0]
            parts.append(f"Die nächste Prüfung ist {subject} {spoken_day(day)}.")
        return " ".join(parts) or f"Für {first} liegt heute kein Lernplan vor."


class Phase6(Children):
    key = "phase6"
    title = "DODENA phase6"
    topics = "vocabulary cards of the children: due, open and recommended cards, learning time"
    domain = "dodena_phase6"
    keys = ("due", "open", "recommended_today", "recommended_tomorrow", "regular_today", "learned_share_today",
            "minutes_today", "last_practiced", "practice_days", "weekly_minutes")

    async def due(self, pod: str, name: str | None) -> str | None:
        """Due cards of one child or of all children."""
        counts = {}
        for child, rows in self.children(pod, name).items():
            cards = [number(value.state.state) for value in rows if value.key == "due"]
            if cards:
                counts[plain(child).split()[0]] = sum(card or 0 for card in cards)
        if not counts:
            return None
        parts = [f"{amount(count, None, 0)} bei {child}" for child, count in counts.items()]
        if len(counts) == 1:
            (child, count), = counts.items()
            return (f"Bei {child} ist eine Vokabel fällig." if count == 1 else
                    f"Bei {child} sind {amount(count, None, 0) if count else 'keine'} Vokabeln fällig.")
        return f"Fällige Vokabeln: {listing(parts)}."
