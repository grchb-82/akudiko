"""Learning plan of the children for the display, read from DODENA MATHEMARCH.

Grades and personal feedback are never read: everybody in the room can see the display.
"""
from datetime import date

from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util

from .const import LEARNING_NAME
from .dodena.learning import Vocabulary, vocabulary
from .learning_tasks import LearningTasks
from .location import clean

PLATFORM = "dodena_learning_manager"
FAMILY = "last_family_notification"      # belongs to the integration, not to a child
NO_SOURCE = "!Nicht eingerichtet"
MAX_CHILDREN = 5
MAX_TEXT = 250     # bytes; an ESPHome text accepts 255
WEEKDAYS = ("MO", "DI", "MI", "DO", "FR", "SA", "SO")


def spoken_day(day: date, today: date) -> str:
    if (day - today).days in (0, 1):
        return ("HEUTE", "MORGEN")[(day - today).days]
    return f"{WEEKDAYS[day.weekday()]} {day:%d.%m.}"


class LearningPlan:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.tasks = LearningTasks(management, PLATFORM)

    async def update(self):
        children = self.children()
        for pod in self.c.options.get("pods", {}):
            await self.m.sync_text(pod, LEARNING_NAME, self.text(pod, children))
        await self.tasks.update({name: self.cards(sensors) for name, sensors in list(children.items())[:MAX_CHILDREN]})

    @staticmethod
    def cards(sensors: dict):
        """Vocabulary cards still open today."""
        state = sensors.get("planned_study")
        if state and state.state == "unavailable":
            return Vocabulary(complete=False)
        # Before the first plan of the day the state is unknown, but the cards are there.
        return vocabulary(state.attributes if state else {})

    def children(self) -> dict[str, dict]:
        """Name of every child with its sensors, by their stable translation keys."""
        devices, found = dr.async_get(self.c.hass), {}
        for entity in er.async_get(self.c.hass).entities.values():
            if entity.platform != PLATFORM or entity.domain != "sensor" or entity.disabled_by or not entity.device_id:
                continue
            device = devices.async_get(entity.device_id)
            state = self.c.hass.states.get(entity.entity_id)
            if device and state and entity.translation_key and entity.translation_key != FAMILY:
                name = device.name_by_user or device.name or ""
                found.setdefault(name, {})[entity.translation_key] = state
        return {name: found[name] for name in sorted(found, key=str.casefold) if clean(name, 12)}

    def text(self, pod, children) -> str:
        """Format described in learning.h."""
        if not children:
            return NO_SOURCE
        entries = [self.entry(name, sensors) for name, sensors in list(children.items())[:MAX_CHILDREN]]
        while len("|".join(("-", *entries)).encode()) > MAX_TEXT:
            entries.pop()
        nearest = self.nearest(pod, list(children)[:len(entries)])
        return "|".join(("-" if nearest is None else str(nearest), *entries))

    def nearest(self, pod, names: list[str]) -> int | None:
        """Child whose beacon is closest to the device, by its first name."""
        label = self.m.crew.closest(pod)
        if label is None:
            return None
        person = (self.m.presence.person_name(label) or label).casefold().split()[:1]
        return next((i for i, name in enumerate(names) if name.casefold().split()[:1] == person), None)

    def entry(self, name, sensors) -> str:
        cards = self.cards(sensors)

        def number(*keys, extra: int = 0) -> str:
            for key in keys:
                try:
                    return str(max(0, round(float(sensors[key].state))) + (extra if key == keys[0] else 0))
                except (KeyError, ValueError, OverflowError):
                    continue
            return ""
        today = dt_util.now().date()
        session = self.day(sensors["next_study_session"].state) if "next_study_session" in sensors else None
        exams = sorted((day, str(exam.get("subject") or ""))
                       for key in ("next_study_session", "exam_preparation_minutes") if key in sensors
                       for exam in sensors[key].attributes.get("exams") or []
                       if (day := self.day(exam.get("exam_date"))) and day >= today)
        day, subject = exams[0] if exams else (None, "")
        return ";".join((
            # The planned minutes of MATHEMARCH do not contain the vocabulary, its completed ones do.
            clean(name, 12), number("planned_study", "learning_budget", extra=cards.planned + cards.done),
            number("completed_study"), number("open_study_tasks", extra=len(cards.collections)), spoken_day(session, today) if session and session >= today else "",
            clean(subject, 12), str((day - today).days) if day else ""))

    @staticmethod
    def day(value) -> date | None:
        return dt_util.parse_date(str(value or "")[:10])
