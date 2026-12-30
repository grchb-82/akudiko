"""One connection by bus or train, wherever it comes from, and how it is told."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from homeassistant.util import dt as dt_util

from .dodena.values import moment, plain

LATE = timedelta(minutes=1)
LEAVE_LATE = timedelta(minutes=1)     # somebody who hurries still gets it
TIMES = {1: "einmal", 2: "zweimal", 3: "dreimal", 4: "viermal"}


@dataclass(frozen=True)
class Journey:
    lines: tuple[str, ...]            # "Bus 260", one for every vehicle
    start: str                        # first stop
    end: str                          # last stop
    planned: datetime
    departure: datetime               # as expected now
    arrival: datetime
    leave: datetime | None = None     # when to go to the first stop; None without a way
    cancelled: bool = False

    def reachable(self, now: datetime) -> bool:
        return self.departure >= now and (self.leave is None or self.leave >= now - LEAVE_LATE)


def clock(at: datetime) -> str:
    """"um 07:42 Uhr", with the day unless it is today."""
    local = dt_util.as_local(at)
    return f"um {local:%H:%M} Uhr" if local.date() == dt_util.now().date() else moment(at)


def delay(journey: Journey) -> str:
    minutes = round((journey.departure - journey.planned).total_seconds() / 60)
    if not minutes:
        return ""
    return f", {abs(minutes)} Minute{'n' if abs(minutes) > 1 else ''} {'später' if minutes > 0 else 'früher'} als geplant"


def named(journey: Journey) -> str:
    return ", dann ".join(plain(line, 40) for line in journey.lines) or "Die Verbindung"


def duration(journey: Journey) -> str:
    """From the first departure to the arrival, for example "1 Stunde 5 Minuten"."""
    hours, minutes = divmod(max(1, round((journey.arrival - journey.departure).total_seconds() / 60)), 60)
    parts = [f"{hours} Stunde{'n' if hours > 1 else ''}" if hours else "", f"{minutes} Minute{'n' if minutes > 1 else ''}" if minutes else ""]
    return " ".join(part for part in parts if part)


def changes(journey: Journey) -> str:
    """"einmal", or nothing for a direct connection."""
    number = len(journey.lines) - 1
    return TIMES.get(number, f"{number}-mal") if number > 0 else ""


def told_duration(journey: Journey) -> str:
    """For example "49 Minuten mit einmal Umsteigen. Nächste Abfahrt um 08:42 Uhr ab Rathaus."."""
    change = f"mit {changes(journey)} Umsteigen" if changes(journey) else "ohne Umsteigen"
    return f"{duration(journey)} {change}. Nächste Abfahrt {clock(journey.departure)} ab {plain(journey.start)}{delay(journey)}."


def told(journey: Journey, *, leave_first: bool = False) -> str:
    """For example "Bus 260 um 07:42 Uhr ab Rathaus. Ankunft in Neustadt um 07:58 Uhr. Reisezeit 16 Minuten. Losgehen um 07:36 Uhr."."""
    ride = f"{named(journey)} {clock(journey.departure)} ab {plain(journey.start)}{delay(journey)}."
    change = f", {changes(journey)} umsteigen" if changes(journey) else ""
    arrival = f"Ankunft in {plain(journey.end)} {clock(journey.arrival)}. Reisezeit {duration(journey)}{change}."
    walks = journey.leave is not None and journey.departure - journey.leave >= LATE
    if leave_first:
        return f"Losgehen {clock(journey.leave if walks else journey.departure)}. {ride} {arrival}"
    return f"{ride} {arrival}{f' Losgehen {clock(journey.leave)}.' if walks else ''}"


def cancellation(journey: Journey) -> str:
    return f"{named(journey)} {clock(journey.planned)} fällt aus."
