"""Briefing of the day: what matters today for the person next to a device.

On request, or by itself in the morning: after the alarm clock was switched off, or as soon as the beacon of the
person has moved. What is personal is told only if the beacon of this person is the closest one. The
bottlenecks come first, see bottlenecks.py; what has nothing to say is left out.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, time as clock_time, timedelta
import logging

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .bottlenecks import Day, find, headline
from .briefing_sentences import asks_for_briefing, person_of
from .const import BRIEFING_OPTION, DOMAIN, NIGHT_NAME
from .dodena.values import MISSING, WEEKDAYS, amount, listing, number, plain, same_name
from .family_calendar import NO_CALENDAR as NOT_CHOSEN, Event, FamilyCalendar
from .journeys import Journey
from .places import most_alike
from .policy import Denied
from .refusal import Refusal
from .school import MATHEMARCH, for_child, for_parents
from .sentences import words
from .spoken_times import spoken_times
from .transit import HOME_ZONE, settings as transit_settings
from .transit_sentences import Trip

_LOGGER = logging.getLogger(__name__)
STORE_VERSION, STORE_KEY = 1, f"{DOMAIN}.briefing"
PARTS = ("bottlenecks", "weather", "appointments", "duties", "connection", "learning", "children")
DEFAULTS = {"automatic": False, "from": "05:30:00", "to": "10:00:00", "parts": list(PARTS), "calendars": []}
CHILD = "child:"                        # before the name of a child that is no person in Home Assistant
MONTHS = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")
MOVED = 120.0                           # seconds since the beacon has moved or the alarm clock was switched off
SETTLE = 4                              # seconds after the alarm clock
LATEST_ALARM = 12                       # hour; an alarm clock in the afternoon starts no briefing
NEXT_RIDE = timedelta(hours=6)
PATIENCE = 20                           # seconds for each part
MOST_TASKS, MOST_EVENTS = 4, 8
WET = {"Regen", "starker Regen", "Gewitter", "Gewitter mit Regen", "Hagel", "Schnee", "Schneeregen"}
SEVERE = ("extreme", "severe")
NOTHING_ON = "Heute steht nichts Besonderes an."
ONLY_INFORMED = "Das erzähle ich nur der Person selbst und allen, die laut Optionen über sie informiert werden."
NO_CALENDAR, NO_ANSWER = "Der Kalender antwortet gerade nicht.", "Weitere Angaben bekomme ich gerade nicht."


def store(hass) -> Store:
    return Store(hass, STORE_VERSION, STORE_KEY)


class Briefing:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.store: Store | None = None               # once it has been read
        self.told: dict[str, str] = {}                # person -> day of the last briefing that came by itself
        self.stopped: dict[str, float] = {}           # device -> when its alarm clock was switched off
        self.speaking: set[str] = set()

    # Options

    def persons(self) -> dict[str, str]:
        """Persons with a beacon, and their names."""
        found = {}
        for label, config in self.c.options.get("beacons", {}).items():
            if config.get("consent") and (person := self.m.presence.person(label)):
                found[person] = self.c.hass.states.get(person).name
        return found

    def settings(self, person: str | None) -> dict:
        config = {**DEFAULTS, **self.c.options.get(BRIEFING_OPTION, {}).get(person, {})}
        config.setdefault("informed", self.children() if person and self.is_parent(person) else [])
        return config

    def is_parent(self, person: str) -> bool:
        """By default the captain and Number One hear about the children."""
        return any(self.m.presence.person(label) == person for label in self.m.crew.members())

    def children(self) -> list[str]:
        """Children of MATHEMARCH, as persons of Home Assistant if there are such."""
        persons = {person: self.m.school.child_of(person) for person in self.persons()}
        known = {child: person for person, child in persons.items() if child}
        return [known.get(child, f"{CHILD}{child}") for child in self.m.school.children()]

    def about(self) -> dict[str, str]:
        """Everybody somebody can be informed about."""
        return self.persons() | {key: key.removeprefix(CHILD) for key in self.children() if key.startswith(CHILD)}

    # Requests

    async def answer(self, pod: str, text: str) -> str | None:
        """The briefing, or None if the sentence asks for something else."""
        if not asks_for_briefing(words(text)):
            return None
        self.c.verify_origin(pod)
        person, name = self.m.codes.person_at(pod), person_of(words(text))
        if name is None:
            return await self.compose(pod, person)
        if (wanted := self.named(name)) is None:
            return f"Für {plain(name.title(), 40)} habe ich kein Tagesbriefing."
        if wanted == person:
            return await self.compose(pod, person)
        if person is None:
            return Refusal(f"{ONLY_INFORMED} Hier empfange ich gerade keinen Beacon.", "KEIN BEACON")
        if wanted not in self.settings(person)["informed"]:
            return Refusal(ONLY_INFORMED, "NICHT BERECHTIGT")
        return await self.day_of(pod, wanted)

    def named(self, name: str) -> str | None:
        """Person or child with a spoken name, also if it was slightly misheard."""
        known = {key: plain(title) for key, title in self.about().items()}
        found = [key for key, title in known.items() if same_name(name, title)]
        if not found:
            first = {title.split()[0].casefold(): key for key, title in known.items() if title}
            found = [first[alike]] if (alike := most_alike(name.casefold(), first)) else []
        return found[0] if len(found) == 1 else None

    # By itself

    async def alarm_changed(self, pod: str, before: str, now: str) -> None:
        """The alarm clock of a device was switched off; a snoozed one will ring again."""
        if now == "Idle" and before in ("Ringing", "Remote", "Snoozed"):
            self.stopped[pod] = self.m.anchors.clock()
            await self.update()

    async def update(self) -> None:
        if self.store is None:
            found = store(self.c.hass)
            self.told = (await found.async_load() or {}) | self.told
            self.store = found
        now, clock = dt_util.now(), self.m.anchors.clock()
        self.stopped = {pod: at for pod, at in self.stopped.items() if clock - at <= MOVED}
        wanting = {person for person in self.persons() if self.settings(person)["automatic"] and self.told.get(person) != now.date().isoformat()}
        for pod in self.stopped:
            if now.hour < LATEST_ALARM and (person := self.m.codes.person_at(pod)) in wanting:
                await self.begin(pod, person, SETTLE)
                wanting.discard(person)
        for person in wanting:
            if self.is_morning(person, now) and (pod := self.next_to(person)):
                await self.begin(pod, person)

    def is_morning(self, person: str, now: datetime) -> bool:
        config = self.settings(person)
        return clock_time.fromisoformat(config["from"]) <= now.time() < clock_time.fromisoformat(config["to"])

    def next_to(self, person: str) -> str | None:
        """Device where a person is who has just moved; a beacon on the bedside table is no reason to speak."""
        now = self.m.anchors.clock()
        labels = [label for label, at in self.m.movement.moved.items()
                  if now - at <= MOVED and self.m.movement.counts(label) and self.m.presence.person(label) == person]
        pod = self.m.calls.strongest(labels) if labels else None
        return pod if pod and self.m.codes.person_at(pod) == person else None

    async def begin(self, pod: str, person: str, delay: float = 0) -> None:
        """Speak at a device, unless it is busy or shall be quiet; then it is tried again later."""
        satellite = self.m.greeting.satellite(pod)
        if (person in self.speaking or satellite is None or not self.m.quiet(pod) or self.m.state(pod, "switch", NIGHT_NAME) == "on"):
            return
        self.speaking.add(person)
        # Stored first: rather no briefing than one that is repeated forever.
        self.told[person] = dt_util.now().date().isoformat()
        await self.store.async_save(self.told)
        self.c.hass.async_create_task(self.speak(pod, person, satellite, delay))

    async def speak(self, pod: str, person: str, satellite: str, delay: float) -> None:
        try:
            await asyncio.sleep(delay)
            text = await self.compose(pod, person)
            # Whoever has left meanwhile takes the personal matters along.
            if self.c.active and self.m.codes.person_at(pod) == person and not await self.m.output.speak(pod, text):
                await self.c.hass.services.async_call("assist_satellite", "announce", {
                    "entity_id": satellite, "message": spoken_times(text)}, blocking=True)
        except Exception as err:  # nothing depends on it
            _LOGGER.warning("The briefing could not be played: %s", type(err).__name__)
        finally:
            self.m.private_talk.used.discard(pod)
            self.speaking.discard(person)

    # Contents

    async def compose(self, pod: str, person: str | None) -> str:
        """All sentences for the person next to a device; without a person only what everybody may hear."""
        config, now = self.settings(person), dt_util.now()
        parts, child = config["parts"], self.m.school.child_of(person) if person else None
        informed = [key for key in config["informed"] if key != person and key in self.about()] if "children" in parts else []
        if person:
            # Neither the log nor the language model shall keep this answer.
            self.m.private_talk.used.add(pod)
        found, duties, lessons, told_children = await asyncio.gather(
            self.part(self.events(config["calendars"], now)), self.part(self.duties(pod, person)),
            self.part(self.m.school.changes(child, now.date()) if child else self.nothing()),
            self.part(self.of_children(informed, now)))
        appointments = found or []
        warnings, severe = self.warnings()
        study = self.study(child)
        journey = self.ride(person, now)
        over = await self.part(self.m.school.over(child, now.date())) if child else None
        texts = [self.greeting(person, now)]
        if "bottlenecks" in parts:
            texts += find(Day(
                now, appointments, {name: events for name, (events, _, _) in (told_children or {}).items()}, severe, journey,
                over, study["exam_tomorrow"], study["tasks"], study["left"]))
        if "weather" in parts:
            texts += [self.weather(now), *(f"Warnung: {text}." for text in warnings + ([] if "bottlenecks" in parts else severe))]
        if "appointments" in parts and (appointments or found is None):
            texts.append(f"Termine heute: {self.listed(appointments, now)}." if appointments else NO_CALENDAR)
        if "duties" in parts:
            texts += duties or []
        if "connection" in parts and journey:
            texts.append(self.connection(pod, person))
        if child and "learning" in parts:
            texts += [for_child(lessons, "heute") if lessons else "", *study["sentences"]]
        for name, (events, exams, school) in (told_children or {}).items():
            own = [event for event in events if event not in appointments]
            said = [text for text in (self.listed(own, now) if own else "", *exams) if text]
            texts += [school, f"{name}: {'; '.join(said)}." if said else ""]
        said = [text for text in texts if text]
        if len(said) == 1:
            said.append(NO_ANSWER if None in (found, duties, told_children) else NOTHING_ON if self.m.calendar.configured() else NOT_CHOSEN)
        return " ".join(said).replace("..", ".")

    async def day_of(self, pod: str, key: str) -> str:
        """What is on today for somebody else, for a person who is informed about him."""
        self.m.private_talk.used.add(pod)
        now, name = dt_util.now(), plain(self.about()[key]).split()[0]
        child = key.removeprefix(CHILD) if key.startswith(CHILD) else self.m.school.child_of(key)
        found, lessons = await asyncio.gather(
            self.part(self.of_children([key], now)),
            self.part(self.m.school.changes(child, now.date()) if child else self.nothing()))
        events = found[name][0] if found else []
        said = [text for text in (for_child(lessons, "heute") if lessons else "",
                                  f"Termine: {self.listed(events, now)}." if events else "", *self.study(child)["sentences"]) if text]
        if not said:
            return NO_ANSWER if found is None else f"Bei {name} steht heute nichts Besonderes an."
        return f"Heute bei {name}: {' '.join(said)}".replace("..", ".")

    @staticmethod
    async def nothing() -> None:
        return None

    @staticmethod
    async def part(work):
        """One source that does not answer must not spoil the rest; then this is None."""
        try:
            async with asyncio.timeout(PATIENCE):
                return await work
        except (Denied, HomeAssistantError, TimeoutError, KeyError, ValueError) as err:
            _LOGGER.warning("A part of the briefing is missing: %s", type(err).__name__)
            return None

    def greeting(self, person: str | None, now: datetime) -> str:
        salute = "Hallo" if now.hour < 4 else "Guten Morgen" if now.hour < 11 else "Guten Tag" if now.hour < 18 else "Guten Abend"
        state = self.c.hass.states.get(person) if person else None
        name = f", {self.m.personal_reminders.addressed(state.name)}" if state else ""
        return f"{salute}{name}. Heute ist {WEEKDAYS[now.weekday()]}, der {now.day}. {MONTHS[now.month - 1]}."

    # Weather

    def weather(self, now: datetime) -> str:
        found = self.m.weather.spoken()
        if "now" not in found:
            return ""
        present, days = found["now"], [day for day in found["days"] if day["day"] == now.date().isoformat()]
        text = []
        if (warmth := number(present.get("temperature"))) is not None:
            text.append(f"Draußen sind es {round(warmth)} Grad" + (f", {present['weather']}." if present.get("weather") else "."))
        if days and (highest := number(days[0].get("temperature"))) is not None and (warmth is None or highest > warmth + 1):
            text.append(f"Es werden bis zu {round(highest)} Grad.")
        today = [hour for hour in found["hours"] if hour["time"].split()[0] == f"{now:%a}" and int(hour["time"][-5:-3]) > now.hour]
        if present.get("weather") not in WET and (wet := next((hour for hour in today if hour.get("weather") in WET), None)):
            text.append(f"Ab {int(wet['time'][-5:-3])} Uhr {wet['weather']}.")
        return " ".join(text)

    def warnings(self) -> tuple[list[str], list[str]]:
        """Headlines of the official warnings: the slight ones and the severe ones."""
        active, slight, severe = self.m.nina.active(), [], []
        for key in active if isinstance(active, dict) else ():
            if key in self.m.nina.details and self.m.nina.relevant(key):
                text = headline(self.m.nina.details[key].get("headline") or "")
                target = severe if self.m.nina.severity(key) in SEVERE else slight
                if text and text not in target:
                    target.append(text)
        return slight[:2], severe[:2]

    # Appointments

    async def events(self, personal: list[str], now: datetime) -> list[Event]:
        """What is still to come today in the calendars of the family and in the given ones."""
        calendars = [*self.m.calendar.calendars(), *(calendar for calendar in personal if self.c.hass.states.get(calendar))]
        return await self.of_calendars(list(dict.fromkeys(calendars)), now)

    async def of_calendars(self, calendars: list[str], now: datetime) -> list[Event]:
        if not calendars:
            return []
        found: dict[tuple, Event] = {}
        for event in FamilyCalendar.on(await self.m.calendar.events(calendars, now.date(), 1), now.date()):
            if event.whole_day or event.end > now:
                found.setdefault((event.start, event.title.casefold()), event)       # the same one in two calendars
        return list(found.values())

    @staticmethod
    def listed(events: list[Event], now: datetime) -> str:
        texts = [FamilyCalendar.spoken(event, now.date()) for event in events]
        more = f" und {len(texts) - MOST_EVENTS} weitere" if len(texts) > MOST_EVENTS else ""
        return "; ".join(texts[:MOST_EVENTS]) + more

    async def of_children(self, keys: list[str], now: datetime) -> dict[str, tuple[list[Event], list[str], str]]:
        """Name -> appointments, exams and what cancelled lessons change."""
        names = self.about()
        result = {}
        for key in keys:
            name = plain(names[key]).split()[0]
            child = key.removeprefix(CHILD) if key.startswith(CHILD) else self.m.school.child_of(key)
            events = [] if key.startswith(CHILD) else await self.of_calendars(
                [calendar for calendar in self.settings(key)["calendars"] if self.c.hass.states.get(calendar)], now)
            school = await self.m.school.changes(child, now.date()) if child else None
            result[name] = events, self.exams(child), for_parents(name, school) if school else ""
        return result

    # Learning, read from MATHEMARCH

    def rows(self, child: str | None) -> list:
        source = self.m.dodena.available().get(MATHEMARCH)
        return source.children("", child).get(child, []) if source and child else []

    def exams(self, child: str | None) -> list[str]:
        """Exams today and tomorrow."""
        today, rows = dt_util.now().date(), self.rows(child)
        near = {today: "heute", today + timedelta(days=1): "morgen"}
        found = self.m.dodena.available()[MATHEMARCH].exams(rows) if rows else []
        return [f"{near[day]} Prüfung in {subject}" for day, subject in found if day in near]

    def study(self, child: str | None) -> dict:
        """Sentences for the child itself, and what the bottlenecks need."""
        result = {"sentences": [], "tasks": 0, "left": 0, "exam_tomorrow": ""}
        if not (rows := self.rows(child)):
            return result
        source, known = self.m.dodena.available()[MATHEMARCH], {value.key: number(value.state.state) for value in rows}
        planned = known.get("planned_study")
        planned = round((known.get("learning_budget") if planned is None else planned) or 0)
        cards, left = source.vocabulary(child), max(0, planned - round(known.get("completed_study") or 0))
        result["tasks"], result["left"] = round(known.get("open_study_tasks") or 0), left + cards.minutes
        exams = self.exams(child)
        result["exam_tomorrow"] = next((text.partition(" in ")[2] for text in exams if text.startswith("morgen")), "")
        texts = result["sentences"]
        if left:
            texts.append(f"Lernzeit heute noch {amount(left, 'min', 0)}.")
        if result["tasks"]:
            texts.append("Eine Aufgabe ist offen." if result["tasks"] == 1 else f"{result['tasks']} Aufgaben sind offen.")
        if cards.cards:
            texts.append(cards.sentence())
        texts += [f"{text[:1].upper()}{text[1:]}." for text in exams]
        return result

    # Duties and tasks

    async def duties(self, pod: str, person: str | None) -> list[str]:
        """What the person is in charge of, and tasks of the released lists that are due."""
        texts, state = [], self.c.hass.states.get(person) if person else None
        if state:
            helpers = self.m.named_helpers.titles()
            mine = [titles[-1] for entity_id, titles in helpers.items()
                    if (helper := self.c.hass.states.get(entity_id)) and helper.state not in MISSING
                    and (same_name(helper.state, state.name) or same_name(state.name.split()[0], helper.state))
                    and self.m.personal_reminders.conditions.readable_at(pod, entity_id)]
            if mine:
                texts.append(f"Deine Zuständigkeiten: {listing([plain(title) for title in sorted(mine, key=str.casefold)])}.")
        # The lists of the children belong to their learning plan.
        others = {profile.get(key) for profile in self.m.learning.tasks.profiles().values() for key in ("todo", "homework")}
        due = []
        for entity_id in self.m.lists.available(pod).values():
            if entity_id not in others:
                due += await self.due(entity_id)
        if due:
            more = f" und {len(due) - MOST_TASKS} weitere" if len(due) > MOST_TASKS else ""
            texts.append(f"Fällig: {'; '.join(due[:MOST_TASKS])}{more}.")
        return texts

    async def due(self, entity_id: str) -> list[str]:
        """Open tasks of a list with a date up to today."""
        answer = await self.c.hass.services.async_call(
            "todo", "get_items", {"entity_id": entity_id, "status": ["needs_action"]}, blocking=True, return_response=True)
        today, found = dt_util.now().date().isoformat(), []
        for item in (answer or {}).get(entity_id, {}).get("items", []):
            if item.get("due") and str(item["due"])[:10] <= today:
                found.append((str(item["due"]), plain(item.get("summary") or "")))
        return [title for _, title in sorted(found) if title]

    # Buses and trains

    def way(self, person: str | None):
        """The way of the person that is set up in DB Info."""
        if person is None or not transit_settings(self.c.options)["saved"] or not self.m.transit.installed():
            return None
        ways = self.m.transit.entries()
        own = [way for way in ways if way.start == person]
        return own[0] if own else None

    def ride(self, person: str | None, now: datetime) -> Journey | None:
        """The next connection, also if it is cancelled."""
        way = self.way(person)
        found = next((journey for journey in (way.journeys if way else ())
                      if (journey.planned if journey.cancelled else journey.departure) >= now), None)
        return found if found and found.planned - now <= NEXT_RIDE else None

    def connection(self, pod: str, person: str | None) -> str:
        way = self.way(person)
        state = self.c.hass.states.get(way.destination)
        text = self.m.transit.tell(pod, way.journeys, Trip(""))
        return f"{'Nach Hause' if way.destination == HOME_ZONE else f'Nach {plain(state.name)}' if state else 'Unterwegs'}: {text}" if text else ""
