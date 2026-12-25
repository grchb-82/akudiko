"""DODENA MATHEMARCH and DODENA phase6: what the children have to learn.

Grades, levels of knowledge and personal feedback are never read: everybody in the room can listen.
"""
from __future__ import annotations

from homeassistant.util import dt as dt_util

from .source import Source
from .values import Value, amount, listing, number, plain, same_name, spoken_day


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
    topics = "learning plan of the children: learning time today, open tasks, next study session, next exams"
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

    async def read(self, about: str | None = None) -> dict:
        result = await super().read(about)
        children = self.children("", None)
        result["exams"] = [{"child": plain(child), "subject": subject, "day": spoken_day(day)}
                           for child, rows in children.items() for day, subject in self.exams(rows)]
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
        parts = []
        if planned is not None:
            parts.append(f"{first} soll heute {amount(planned, 'min', 0)} lernen"
                         + (f", davon sind {amount(done, 'min', 0)} geschafft." if done else "."))
        if tasks:
            parts.append("Eine Aufgabe ist noch offen." if tasks == 1 else f"{amount(tasks, None, 0)} Aufgaben sind noch offen.")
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
