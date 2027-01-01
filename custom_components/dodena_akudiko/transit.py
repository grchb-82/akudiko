"""Next connections by bus and train: those set up in the integration DB Info, and optionally any others.

DB Info (https://github.com/EiS94/db_info) knows the ways of the family, for example "Anna -> Schule".
Everything else comes from timetable.py, and only if the administrator has allowed it.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging
import time

from homeassistant.core import State
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import TRANSIT_OPTION
from .dodena.values import MISSING, plain
from .journeys import Journey, cancellation, told, told_duration
from .scope import akin
from .timetable import TROUBLE, NoAnswer, Timetable, name_words
from .transit_sentences import HOME, Trip, about_transit, by_road, goes_on, how_long, transit_question, with_place, without_place

_LOGGER = logging.getLogger(__name__)
DB_INFO, START, DESTINATION = "db_info", "Startpunkt", "Ziel"     # as DB Info stores them
HOME_ZONE = "zone.home"
ON_FOOT = "Fußweg"         # DB Info lists the way between two stops as a line
DEFAULTS = {"saved": True, "search": False}
FOLLOWS = 120.0            # seconds in which "Und der danach?" goes on
PATIENCE = 12.0           # seconds for all requests of one question
MOST_TOLD = 3              # persons in one answer
NOT_SAVED = "Dafür ist in DB Info keine Verbindung angelegt."
NOT_SEARCHED = "Dafür ist in DB Info keine Verbindung angelegt, und die Suche nach anderen Zielen ist ausgeschaltet."
SWITCHED_OFF = "Die Fahrplansuche ist ausgeschaltet. Einschalten lässt sie sich in den AKUDIKO-Optionen unter Bus und Bahn."
NO_ROADS = "Fahrzeiten mit dem Auto, mit dem Rad oder zu Fuß kenne ich nicht. Ich kenne nur Bus und Bahn."
WHERE_TO = "Wohin möchtest du fahren?"
NOTHING_NOW = "Dafür kenne ich gerade keine Verbindung."
NO_FURTHER = "Weitere Verbindungen kenne ich gerade nicht."
UNKNOWN_PLACE = "Den Ort {} kenne ich nicht."


def settings(options: dict) -> dict:
    return {**DEFAULTS, **options.get(TRANSIT_OPTION, {})}


@dataclass(frozen=True)
class Saved:
    """One entry of DB Info."""
    start: str                 # entity of a zone or person
    destination: str
    journeys: tuple[Journey, ...]


@dataclass(frozen=True)
class Told:
    """Last answer at a device."""
    at: float
    journey: Journey
    further: tuple[Journey, ...]
    trip: Trip


def instant(value: object):
    found = dt_util.parse_datetime(value) if isinstance(value, str) else None
    return found.replace(tzinfo=found.tzinfo or dt_util.get_default_time_zone()) if found else None


def from_sensor(state: State) -> Journey | None:
    """Connection of a sensor of DB Info."""
    values = state.attributes
    planned, arrival = instant(values.get("Departure Time")), instant(values.get("Arrival Time Real")) or instant(values.get("Arrival Time"))
    lines = tuple(part.strip() for part in str(values.get("Name") or "").split("->") if part.strip() not in ("", ON_FOOT))
    if state.state in MISSING or planned is None or arrival is None or not lines:
        return None
    problem = str(values.get("Problems") or "").upper()
    return Journey(lines, str(values.get("Departure") or ""), str(values.get("Arrival") or ""), planned,
                   instant(values.get("Departure Time Real")) or planned, arrival, instant(values.get("Leave At")),
                   "CANCEL" in problem or "STOP_NOT" in problem)


class Transit:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.clock = time.monotonic
        self.timetable = Timetable(self.c.hass)
        self.last: dict[str, Told] = {}
        self.wanted: dict[str, Trip] = {}         # device -> question that waits for the place

    def installed(self) -> bool:
        return bool(self.c.hass.config_entries.async_loaded_entries(DB_INFO))

    def available(self) -> bool:
        config = settings(self.c.options)
        return config["search"] or config["saved"] and self.installed()

    # Questions

    async def answer(self, pod: str, text: str) -> str | None:
        """Answer to a fixed question, or None if it is about something else."""
        wanted = self.wanted.pop(pod, None)
        if by_road(text):
            return NO_ROADS
        if not self.available():
            return None
        if (wanted and self.m.talk.answers.get(pod) == WHERE_TO and not self.m.talk.ended(pod, text)
                and (trip := with_place(text, wanted))):
            return await self.ask(pod, trip)
        if how_long(text):
            return self.lasting(pod)
        if goes_on(text):
            return self.further(pod)
        if (trip := transit_question(text, dt_util.now())) is None or trip.person and self.person(trip.person) is None:
            return None
        return await self.ask(pod, trip)

    def incomplete(self, pod: str, text: str) -> str | None:
        """What is missing for an answer, if nothing else has understood the question. The language model would only guess."""
        trip = without_place(text)
        if not self.available():
            complete = transit_question(text, dt_util.now())
            return SWITCHED_OFF if trip or about_transit(text) or complete and complete.sure else None
        if trip is None:
            return None
        self.c.verify_origin(pod)
        self.wanted[pod] = trip
        return WHERE_TO

    def recent(self, pod: str) -> Told | None:
        told_last = self.last.get(pod)
        return told_last if told_last and self.clock() - told_last.at <= FOLLOWS else None

    def lasting(self, pod: str) -> str | None:
        """How long the connection told last takes."""
        if (told_last := self.recent(pod)) is None:
            return None
        self.c.verify_origin(pod)
        return told_duration(told_last.journey)

    def further(self, pod: str) -> str | None:
        """The connection after the one told last."""
        if (told_last := self.recent(pod)) is None:
            return None
        self.c.verify_origin(pod)
        return self.tell(pod, told_last.further, told_last.trip) or NO_FURTHER

    async def ask(self, pod: str, trip: Trip) -> str | None:
        """Answer in a sentence. None only if the question is perhaps not about buses and trains."""
        self.c.verify_origin(pod)
        self.last.pop(pod, None)
        config, person = settings(self.c.options), self.person(trip.person) if trip.person else None
        groups = self.fitting(pod, trip, person) if config["saved"] else []
        for group in groups:
            if answer := self.tell_saved(pod, group, trip, person):
                return answer
        if not trip.sure:
            return None
        if config["search"] and trip.destination:
            return await self.search(pod, trip, person)
        return NOTHING_NOW if groups else NOT_SEARCHED if trip.destination else NOT_SAVED

    # Which connection is told

    def choose(self, journeys: tuple[Journey, ...], trip: Trip) -> int | None:
        """Position of the connection that was asked for."""
        now = dt_util.utcnow()
        if trip.arrive and trip.at:
            fitting = [i for i, journey in enumerate(journeys) if journey.arrival <= trip.at and journey.reachable(now)]
            fitting.reverse()
        else:
            fitting = [i for i, journey in enumerate(journeys) if journey.reachable(now) and (trip.at is None or journey.departure >= trip.at)]
        fitting = [i for i in fitting if not journeys[i].cancelled]
        buses = [i for i in fitting if trip.bus and "bus" in journeys[i].lines[0].casefold()]
        return next(iter(buses or fitting), None)

    def tell(self, pod: str, journeys: tuple[Journey, ...], trip: Trip) -> str | None:
        """The answer for one way; the device remembers what comes after it."""
        place, now = self.choose(journeys, trip), dt_util.utcnow()
        earliest = max(now, trip.at) if trip.at and not trip.arrive else now
        missing = [cancellation(journey) for journey in journeys[:place] if journey.cancelled and journey.planned >= earliest][:1]
        if place is None:
            return f"{missing[0]} {NO_FURTHER}" if missing else None
        journey = journeys[place]
        self.last[pod] = Told(self.clock(), journey, journeys[place + 1:], trip)
        return " ".join([*missing, told_duration(journey) if trip.lasts else told(journey, leave_first=trip.leave)])

    # DB Info

    def entries(self) -> list[Saved]:
        registry, found = er.async_get(self.c.hass), []
        for entry in self.c.hass.config_entries.async_loaded_entries(DB_INFO):
            numbered = sorted((int(entity.unique_id.rpartition("_")[2]), entity.entity_id)
                              for entity in er.async_entries_for_config_entry(registry, entry.entry_id)
                              if entity.domain == "sensor" and entity.unique_id.rpartition("_")[2].isdigit())
            states = [self.c.hass.states.get(entity_id) for _, entity_id in numbered]
            journeys = sorted((journey for state in states if state and (journey := from_sensor(state))), key=lambda journey: journey.departure)
            if (start := entry.data.get(START)) and (destination := entry.data.get(DESTINATION)):
                found.append(Saved(start, destination, tuple(journeys)))
        return found

    def titles(self, entity_id: str) -> list[str]:
        """Name and aliases of a zone or person."""
        if entity := er.async_get(self.c.hass).async_get(entity_id):
            return self.m.scope.titles(entity)
        state = self.c.hass.states.get(entity_id)
        return [state.name] if state else []

    def called(self, spoken: str, entity_id: str, stops: set[str] = frozenset()) -> bool:
        """Whether a zone, a person or one of these stops was named."""
        if spoken == HOME:
            return entity_id == HOME_ZONE
        wanted = name_words(spoken)
        return bool(wanted) and any(all(any(akin(word, part) for part in name_words(title)) for word in wanted)
                                    for title in (*self.titles(entity_id), *stops))

    def person(self, spoken: str) -> str | None:
        """Entity of a person, also for "Annas"."""
        found = [state.entity_id for state in self.c.hass.states.async_all("person") if self.called(spoken, state.entity_id)]
        return found[0] if len(found) == 1 else None

    def speaker(self, pod: str) -> str | None:
        """Person whose beacon is closest to the device."""
        label = self.m.crew.closest(pod)
        return self.m.presence.person(label) if label else None

    def at_home(self, person: str) -> bool:
        state = self.c.hass.states.get(person)
        return bool(state) and (state.state == "home" or HOME_ZONE in (state.attributes.get("in_zones") or ()))

    def fitting(self, pod: str, trip: Trip, person: str | None) -> list[list[Saved]]:
        """Saved ways that fit the question, the best ones first; ways of the same rank belong together."""
        speaker, ranked = self.speaker(pod), {}
        for saved in self.entries():
            if trip.destination and not self.called(trip.destination, saved.destination, {journey.end for journey in saved.journeys}):
                continue
            if trip.origin:
                rank = 0 if self.called(trip.origin, saved.start, {journey.start for journey in saved.journeys}) else None
            elif person:
                rank = (0 if saved.start == person else 1 if self.called(trip.person, saved.destination)
                        else 2 if saved.start == HOME_ZONE and self.at_home(person) else None)
            else:
                # Where the others are is only told if it is about them, or about the way home.
                rank = (0 if saved.start == speaker else 1 if saved.start == HOME_ZONE
                        else 2 if trip.destination == HOME or self.at_home(saved.start) else None)
            if rank is not None:
                ranked.setdefault(rank, []).append(saved)
        return [ranked[rank] for rank in sorted(ranked)]

    def tell_saved(self, pod: str, group: list[Saved], trip: Trip, person: str | None) -> str | None:
        """Answer from ways of the same rank; with several of them everyone is told with its name."""
        parts = []
        for saved in group[:MOST_TOLD]:
            if answer := self.tell(pod, saved.journeys, trip):
                own = saved.start in (HOME_ZONE, person, self.speaker(pod))
                state = self.c.hass.states.get(saved.destination if own else saved.start)
                parts.append((plain(state.name) if state else "", answer, own))
        if len(parts) == 1:
            name, answer, own = parts[0]
            return answer if own or trip.origin else f"{name}: {answer}"
        if len(parts) > 1:
            self.last.pop(pod, None)          # it would not be clear which one goes on
        return " ".join(f"{name}: {answer}" for name, answer, _ in parts) or None

    # Any other way

    def zone(self, spoken: str) -> str | None:
        """Coordinates of home or of another zone of Home Assistant."""
        zones = [HOME_ZONE, *(state.entity_id for state in self.c.hass.states.async_all("zone") if state.entity_id != HOME_ZONE)]
        for entity_id in zones:
            state = self.c.hass.states.get(entity_id)
            if state and self.called(spoken, entity_id) and "latitude" in state.attributes and "longitude" in state.attributes:
                return f"{state.attributes['latitude']:.5f},{state.attributes['longitude']:.5f}"
        return None

    async def search(self, pod: str, trip: Trip, person: str | None) -> str:
        if person and not trip.origin and not self.at_home(person):
            # Where somebody is does not leave the house.
            return NOT_SAVED
        try:
            async with asyncio.timeout(PATIENCE):
                places = []
                for name in (trip.origin or HOME, trip.destination):
                    if (found := self.zone(name) or await self.timetable.find(name)) is None:
                        return UNKNOWN_PLACE.format(plain(name).title())
                    places.append(found)
                journeys = await self.timetable.journeys(*places, trip.at, trip.arrive)
        except (NoAnswer, TimeoutError) as err:
            _LOGGER.warning("The timetable service could not be asked: %s", err or type(err).__name__)
            return TROUBLE
        return self.tell(pod, tuple(journeys), trip) or NOTHING_NOW
