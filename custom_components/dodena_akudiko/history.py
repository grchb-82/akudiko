"""Past values of released entities, and the former whereabouts of the authorized person.

Home Assistant keeps every state for some days and hourly values of sensors with
long-term statistics for ever.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from functools import partial

from homeassistant.core import State
from homeassistant.util import dt as dt_util

from .dodena.values import MISSING, amount, duration, moment, number, plain, readable
from .policy import Denied
from .refusal import Refusal

MAX_SPAN = timedelta(days=750)
MAX_ROWS = 40
STATE_SPAN = timedelta(days=2)          # longer periods of a sensor are taken from the statistics
NOT_YOURS = Refusal("Frühere Daten einer Person sage ich nur ihr selbst.", "NICHT BERECHTIGT")
UNAVAILABLE = {"result": "Home Assistant records no history"}
NOTHING = {"result": "no data for this period"}
PLACES = {"home": "zuhause", "not_home": "unterwegs"}


def period(start: str, end: str | None) -> tuple[datetime, datetime]:
    """Local times of the request; the end is at most now."""
    first, last = (parsed(value) if value else dt_util.now() for value in (start, end))
    last = min(last, dt_util.now())
    if not first < last or last - first > MAX_SPAN:
        raise Denied("invalid period")
    return first, last


def parsed(value: str) -> datetime:
    result = dt_util.parse_datetime(value)
    if result is None:
        if (day := dt_util.parse_date(value)) is None:
            raise Denied("invalid period")
        result = dt_util.start_of_local_day(day)
    return result if result.tzinfo else result.replace(tzinfo=dt_util.get_default_time_zone())


class History:
    def __init__(self, management):
        self.m = management
        self.c = management.c

    def available(self) -> bool:
        return "recorder" in self.c.hass.config.components

    async def states(self, entity_id: str, first: datetime, last: datetime) -> list:
        """Recorded states, starting with the one that was valid at the beginning."""
        from homeassistant.components.recorder import get_instance, history
        found = await get_instance(self.c.hass).async_add_executor_job(partial(
            history.state_changes_during_period, self.c.hass, dt_util.as_utc(first), dt_util.as_utc(last), entity_id))
        return found.get(entity_id, [])

    async def statistics(self, entity_id: str, first: datetime, last: datetime, step: str) -> list[dict]:
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period
        found = await get_instance(self.c.hass).async_add_executor_job(
            statistics_during_period, self.c.hass, dt_util.as_utc(first), dt_util.as_utc(last), {entity_id}, step, None,
            {"mean", "min", "max", "change"})
        return found.get(entity_id, [])

    async def of_entity(self, pod: str, entity_id: str, start: str, end: str | None) -> dict:
        """What happened with an entity that may be read at this device."""
        state = self.c.require(pod, entity_id, write=False)
        return await self.values(entity_id, state, *period(start, end))

    async def values(self, entity_id: str, state, first: datetime, last: datetime) -> dict:
        if not self.available():
            return UNAVAILABLE
        head = {"name": plain(state.name), "from": moment(first), "to": moment(last)}
        unit = state.attributes.get("unit_of_measurement")
        if unit or state.attributes.get("state_class"):
            return {**head, **(await self.measured(entity_id, unit, first, last) or NOTHING)}
        rows = await self.states(entity_id, first, last)
        return {**head, **(self.changes(state, rows, first, last) or NOTHING)}

    async def measured(self, entity_id: str, unit: str | None, first: datetime, last: datetime) -> dict | None:
        """Lowest, highest and mean value, or the consumption of a counter."""
        # Whole days need less data; a part of a day is taken from the hours.
        long = last - first > timedelta(days=60)
        rows = await self.statistics(entity_id, first, last, "day" if long else "hour")
        spoken = partial(amount, unit=unit)
        from homeassistant.components.recorder import get_instance
        forgotten = dt_util.now() - timedelta(days=get_instance(self.c.hass).keep_days)
        if rows and (last - first > STATE_SPAN or first < forgotten or any(row.get("change") is not None for row in rows)):
            changes = [row["change"] for row in rows if row.get("change") is not None]
            if changes:
                return {"total": spoken(sum(changes))}
            known = [row for row in rows if row.get("mean") is not None]
            if known:
                return {"lowest": spoken(min(row["min"] for row in known)), "highest": spoken(max(row["max"] for row in known)),
                        "mean": spoken(sum(row["mean"] for row in known) / len(known))}
        found = [(row.last_updated, value) for row in await self.states(entity_id, first, last)
                 if (value := number(row.state)) is not None]
        if not found:
            return None
        # Every value counts as long as it was valid.
        ends = [stamp for stamp, _ in found[1:]] + [last]
        weights = [max(0.001, (end - max(stamp, first)).total_seconds()) for (stamp, _), end in zip(found, ends)]
        mean = sum(value * weight for (_, value), weight in zip(found, weights)) / sum(weights)
        low, high = min(found, key=lambda row: row[1]), max(found, key=lambda row: row[1])
        return {"lowest": f"{spoken(low[1])} ({moment(low[0])})", "highest": f"{spoken(high[1])} ({moment(high[0])})",
                "mean": spoken(mean), "first": spoken(found[0][1]), "last": spoken(found[-1][1])}

    @staticmethod
    def changes(state, rows: list, first: datetime, last: datetime, places: dict | None = None) -> dict | None:
        """How long every state lasted, and the last changes with their time."""
        spans: list[tuple[str, datetime, datetime]] = []
        for row, following in zip(rows, [*rows[1:], None]):
            end = following.last_changed if following else last
            if row.state in MISSING:
                continue
            if places is not None:
                text = places.get(row.state, plain(row.state))
            else:
                # A recorded row lacks some properties of a state.
                text = readable(State(state.entity_id, row.state, state.attributes))
            start = max(row.last_changed, first)
            if spans and spans[-1][0] == text and spans[-1][2] == start:
                spans[-1] = text, spans[-1][1], end
            else:
                spans.append((text, start, end))
        if not spans:
            return None
        totals: dict[str, float] = {}
        for text, start, end in spans:
            totals[text] = totals.get(text, 0.0) + (end - start).total_seconds() / 60
        return {"duration": {text: duration(minutes) for text, minutes in totals.items()},
                "changes": [f"{text} from {moment(start)} to {moment(end)}" for text, start, end in spans[-MAX_ROWS:]]}

    async def of_person(self, pod: str, name: str | None, start: str, end: str | None) -> dict:
        """Former whereabouts, only for the person herself and only after her code."""
        codes = self.m.codes
        person = codes.person_at(pod)
        state = self.c.hass.states.get(person) if person else None
        if name and state and name.strip().casefold() not in {state.name.casefold(), state.name.casefold().split()[0]}:
            return {"say": NOT_YOURS}
        if problem := codes.gate(pod):
            return {"say": problem}
        self.m.private_talk.used.add(pod)
        if not self.available():
            return UNAVAILABLE
        first, last = period(start, end)
        rows = await self.states(person, first, last)
        return {"name": plain(state.name), **(self.changes(state, rows, first, last, PLACES) or NOTHING)}

    async def of_health(self, pod: str, value: str, start: str, end: str | None) -> dict:
        """Past values of SOMA, as far as Home Assistant has recorded them."""
        from .dodena.soma import VALUES, Soma
        if problem := self.m.dodena.refusal(pod, Soma.key):
            return {"say": problem}
        wanted = value.casefold().split()
        found = [key for key, name in VALUES.items() if all(word in name.casefold() for word in wanted)]
        states = [state for key in found if (state := self.c.hass.states.get(key))]
        if not states:
            return {"result": "unknown value", "known": sorted(name for key, name in VALUES.items() if self.c.hass.states.get(key))}
        return await self.values(states[0].entity_id, states[0], *period(start, end))
