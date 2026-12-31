"""What could go wrong today: fixed rules, the most urgent first and never more than three."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .dodena.values import amount, plain
from .family_calendar import Event, spoken_time
from .journeys import Journey, cancellation, clock, named

MOST = 3
TIGHT = timedelta(minutes=15)           # between two appointments at different places
LONG = timedelta(hours=5)               # work or an excursion; what lies within it is part of it
SOON = timedelta(hours=3)               # a connection matters only if it is the next one
LATE = timedelta(minutes=10)
AFTERNOON, EVENING = 14, 19             # hours between which the children learn


@dataclass
class Day:
    """Everything that the rules look at; what is unknown stays empty."""
    now: datetime
    events: list[Event] = field(default_factory=list)                  # of the person and of the family
    children: dict[str, list[Event]] = field(default_factory=dict)     # those the person is informed about
    warnings: list[str] = field(default_factory=list)                  # only the severe ones
    journey: Journey | None = None
    lessons_end: datetime | None = None
    exam_tomorrow: str = ""
    open_tasks: int = 0
    learning: int = 0                                                   # minutes that are left today


def timed(events: list[Event], now: datetime) -> list[Event]:
    return sorted(event for event in events if not event.whole_day and event.end > now)


def clashing(first: Event, second: Event) -> bool:
    """Whether two appointments cannot both be kept."""
    if not (first.start < second.end and second.start < first.end) or first.title.casefold() == second.title.casefold():
        return False
    outer, inner = sorted((first, second), key=lambda event: event.start - event.end)
    return not (outer.end - outer.start >= LONG and outer.start <= inner.start and inner.end <= outer.end)


def find(day: Day) -> list[str]:
    """Sentences about the bottlenecks of a day; usually there are none."""
    found: list[tuple[int, datetime, str]] = [(0, day.now, f"Es gilt eine Warnung: {warning}.") for warning in day.warnings]
    if (journey := day.journey) and journey.planned - day.now <= SOON:
        if journey.cancelled:
            found.append((1, journey.planned, cancellation(journey)))
        elif journey.departure - journey.planned >= LATE:
            minutes = round((journey.departure - journey.planned).total_seconds() / 60)
            found.append((1, journey.planned, f"{named(journey)} {clock(journey.planned)} fährt {minutes} Minuten später."))
    events = timed(day.events, day.now)
    for number, event in enumerate(events):
        for other in events[number + 1:]:
            if clashing(event, other):
                begins = spoken_time(max(event.start, other.start))
                found.append((2, other.start, f"{event.title} und {other.title} überschneiden sich um {begins}."))
        following = next((other for other in events[number + 1:] if other.start >= event.end), None)
        if following and event.place and following.place and event.place.casefold() != following.place.casefold():
            between = following.start - event.end
            if between <= TIGHT:
                minutes = round(between.total_seconds() / 60)
                found.append((3, following.start, f"Zwischen {event.title} und {following.title} "
                              + (f"bleiben nur {minutes} Minuten für den Weg." if minutes > 1 else "bleibt keine Zeit für den Weg.")))
    if day.exam_tomorrow and (day.open_tasks or day.learning):
        rest = ("eine Aufgabe ist" if day.open_tasks == 1 else f"{day.open_tasks} Aufgaben sind" if day.open_tasks
                else f"{amount(day.learning, 'min', 0)} Lernzeit sind")
        found.append((4, day.now, f"Morgen ist die Prüfung in {day.exam_tomorrow}, und {rest} noch offen."))
    if day.learning and (free := free_minutes(day, events)) < day.learning:
        found.append((5, day.now, f"Für {amount(day.learning, 'min', 0)} Lernzeit "
                      + (f"bleiben zwischen den Terminen nur {amount(free, 'min', 0)}." if free else "ist zwischen den Terminen kein Platz.")))
    for name, theirs in day.children.items():
        for other in timed(theirs, day.now):
            if other not in events and (event := next((event for event in events if clashing(event, other)), None)):
                found.append((6, other.start, f"{event.title} liegt gleichzeitig mit {other.title} von {name}."))
    result: list[str] = []
    for _, _, text in sorted(found):
        if text not in result:
            result.append(text)
    return result[:MOST]


def free_minutes(day: Day, events: list[Event]) -> int:
    """Time between school and evening that no appointment takes."""
    at = max(day.now, day.lessons_end or day.now.replace(hour=AFTERNOON, minute=0, second=0, microsecond=0))
    evening, free = day.now.replace(hour=EVENING, minute=0, second=0, microsecond=0), timedelta()
    if at >= evening:
        return day.learning             # in the evening everybody has to decide alone
    for event in events:
        if event.end <= at:
            continue
        free += max(timedelta(), min(event.start, evening) - at)
        at = max(at, event.end)
    return round((free + max(timedelta(), evening - at)).total_seconds() / 60)


def headline(text: object) -> str:
    return plain(text, 120).rstrip(" .")
