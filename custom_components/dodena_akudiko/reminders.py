"""Spoken reminders of appointments, at the AKUDIKO next to the person concerned.

Home Assistant does not pass on the reminders set in a calendar. The lead time
is therefore an option of each calendar.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time as day_time, timedelta
import logging
import re
import time

from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .const import CALENDARS_OPTION, NIGHT_NAME, PERSONS_OPTION, REMINDER_NAME, REMINDERS_OPTION
from .dodena.values import listing
from .family_calendar import Event, spoken_length
from .location import clean
from .nina import printable
from .policy import Denied
from .spoken_times import spoken_times

_LOGGER = logging.getLogger(__name__)
DEFAULT_LEAD, DEFAULT_EVENING = 15, True
LEADS = (0, 5, 10, 15, 30, 60, 120)        # minutes; 0 switches the reminder off
EVENING, EVENING_END = day_time(19), day_time(21)
REFRESH = 300.0                            # seconds between two readings of a calendar


@dataclass(frozen=True)
class Reminder:
    event: Event
    owner: str | None            # person of a personal calendar
    evening: bool = False        # on the evening before, for appointments of a whole day


def setting(options: dict, calendar: str) -> tuple[int, bool]:
    """Lead time in minutes and whether whole days are announced on the evening before."""
    stored = options.get(REMINDERS_OPTION, {}).get(calendar, {})
    return stored.get("lead", DEFAULT_LEAD), stored.get("evening", DEFAULT_EVENING)


class Reminders:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.clock = time.monotonic
        self.read_at: tuple | None = None                       # time, day and calendars of the last reading
        self.known: list[tuple[str, str | None, Event]] = []     # calendar, owner, appointment
        self.waiting: dict[tuple[Reminder, str], bool] = {}      # reminder and device -> show it if it stays unspoken
        self.done: dict[Reminder, datetime] = {}                 # until when it must not be repeated

    def sources(self) -> dict[str, str | None]:
        """Calendars with their owner; a family calendar belongs to nobody."""
        options, exists = self.c.options, self.c.hass.states.get
        personal = {calendar: person for person, data in options.get(PERSONS_OPTION, {}).items()
                    for calendar in data.get("calendars", [])}
        family = dict.fromkeys(options.get(CALENDARS_OPTION, []))
        return {calendar: owner for calendar, owner in (personal | family).items() if exists(calendar)}

    async def update(self) -> None:
        now = dt_util.now()
        await self.read(now)
        self.done = {reminder: until for reminder, until in self.done.items() if until > now}
        for reminder in self.due(now):
            self.done[reminder] = self.end(reminder)
            self.distribute(reminder)
        await self.deliver(now)

    async def read(self, now: datetime) -> None:
        sources, today = self.sources(), now.date()
        if self.read_at and self.clock() - self.read_at[0] < REFRESH and self.read_at[1:] == (today, sources):
            return
        self.read_at, known = (self.clock(), today, sources), []
        for calendar, owner in sources.items():
            if not any(setting(self.c.options, calendar)):
                continue
            try:
                known += [(calendar, owner, event) for event in await self.m.calendar.events([calendar], today, 2)]
            except (HomeAssistantError, TimeoutError, ValueError):
                _LOGGER.debug("Reminders: a calendar could not be read")
                known += [entry for entry in self.known if entry[0] == calendar]
        self.known = known

    def due(self, now: datetime) -> list[Reminder]:
        found, shared = [], {event for _, owner, event in self.known if owner is None}
        for calendar, owner, event in self.known:
            if owner and event in shared:
                continue
            lead, evening = setting(self.c.options, calendar)
            if event.whole_day:
                begins_tomorrow = event.start.date() == now.date() + timedelta(days=1)
                reminder = Reminder(event, owner, True)
                due = evening and begins_tomorrow and EVENING <= now.time() < EVENING_END
            else:
                reminder = Reminder(event, owner)
                due = lead and event.start - timedelta(minutes=lead) <= now < event.start
            if due and reminder not in self.done and reminder not in found:
                found.append(reminder)
        return found

    @staticmethod
    def end(reminder: Reminder) -> datetime:
        """A reminder for the next day expires in the evening, any other with the beginning."""
        start = reminder.event.start
        return start if not reminder.evening else start - timedelta(minutes=1)

    # Where

    def distribute(self, reminder: Reminder) -> None:
        """Choose the devices that speak; the others of the family calendar show the appointment."""
        persons = self.m.calls.persons()
        if reminder.owner:
            labels = [label for labels in persons.values() for label in labels
                      if self.m.presence.person(label) == reminder.owner]
            if pod := self.m.calls.strongest(labels):
                self.waiting[reminder, pod] = False
            return
        words = set(re.findall(r"\w+", reminder.event.title.casefold()))
        named = {name: labels for name, labels in persons.items()
                 if set(re.findall(r"\w+", name.casefold().split()[0])) <= words}
        speaking = {self.m.calls.strongest(labels) for labels in (named or persons).values()} - {None}
        if not named or not speaking:
            for pod in self.c.options.get("pods", {}):
                if pod not in speaking:
                    self.c.hass.async_create_task(self.show(pod, reminder))
        for pod in speaking:
            self.waiting[reminder, pod] = True

    # Speaking

    async def deliver(self, now: datetime) -> None:
        """Speak what is waiting; a busy device gets it as soon as it is free."""
        pods: dict[str, list[Reminder]] = {}
        for (reminder, pod), shown in list(self.waiting.items()):
            if self.end(reminder) <= now:
                del self.waiting[reminder, pod]
            elif self.m.state(pod, "switch", NIGHT_NAME) == "on":
                del self.waiting[reminder, pod]
                if shown:
                    await self.show(pod, reminder)
            else:
                pods.setdefault(pod, []).append(reminder)
        for pod, reminders in pods.items():
            satellite = self.m.greeting.satellite(pod)
            if satellite is None or not self.m.quiet(pod):
                continue
            for reminder in reminders:
                del self.waiting[reminder, pod]
            self.c.hass.async_create_task(self.speak(satellite, self.text(reminders, now)))

    async def speak(self, satellite: str, text: str) -> None:
        try:
            await self.c.hass.services.async_call(
                "assist_satellite", "announce", {"entity_id": satellite, "message": spoken_times(text)}, blocking=True)
        except Exception as err:  # the next reminder must not be lost because of this one
            _LOGGER.warning("Reminder could not be played: %s", type(err).__name__)

    @staticmethod
    def text(reminders: list[Reminder], now: datetime) -> str:
        """One announcement for everything that is due at a device."""
        parts = []
        if tomorrow := [reminder.event.title for reminder in reminders if reminder.evening and not reminder.owner]:
            parts.append(f"Morgen: {listing(tomorrow)}.")
        if any(reminder.evening and reminder.owner for reminder in reminders):
            parts.append("Du hast morgen einen Termin.")
        for reminder in sorted((r for r in reminders if not r.evening), key=lambda r: r.event):
            event = reminder.event
            minutes = max(1, round((event.start - now).total_seconds() / 60))
            when = "In einer Minute" if minutes == 1 else f"In {spoken_length(minutes).replace('eine Stunde', 'einer Stunde')}"
            # Nobody else in the room shall learn what a personal appointment is about.
            parts.append(f"Du hast {when[0].lower()}{when[1:]} einen Termin." if reminder.owner else
                         f"{when}: {event.title}{f', {event.place}' if event.place else ''}.")
        return " ".join(parts).replace("..", ".")

    # Display

    async def show(self, pod: str, reminder: Reminder) -> None:
        event = reminder.event
        when = "MORGEN" if reminder.evening else f"{event.start:%H:%M}"
        await self.note(pod, self.end(reminder), when, event.title, event.place)

    async def note(self, pod: str, end: datetime, when: str, title: str, place: str = "") -> str:
        """Format described in reminder.h; the device removes the note by itself. Returns what was sent."""
        if not self.m.offers(pod, "text", REMINDER_NAME):
            return ""
        title, place = (clean(printable(text).replace(",", " "), 40) for text in (title, place))
        # After midnight the minutes of the day continue, so that the end stays in the future.
        minute = (end.date() - dt_util.now().date()).days * 1440 + end.hour * 60 + end.minute
        value = f"{minute},{when},{title},{place}"
        try:
            await self.m.set_pod_entity(pod, "text", REMINDER_NAME, "set_value", value=value)
        except (Denied, HomeAssistantError, TimeoutError):
            _LOGGER.debug("Reminder could not be shown")
        return value
