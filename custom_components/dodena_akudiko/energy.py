"""Consumption, costs and yields as they are set up in the energy dashboard of Home Assistant.

The sources, the prices and the devices are taken from there, so nothing has to be released one by
one. All figures come from the long-term statistics and are calculated here, never by the language model.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from functools import partial
import time

from homeassistant.core import valid_entity_id
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util

from .const import ENERGY_OPTION
from .dodena.values import MISSING, listing, number, plain, spoken_number
from .energy_sentences import (AMOUNT, BATTERY, COST, ELECTRICITY, FEED_IN, GAS, GRID, NOW, SOLAR, TOP, WATER, Question, Span,
                               day, energy_question)
from .refusal import Refusal
from .scope import akin
from .sentences import words

GOES_ON = 120.0              # seconds in which "Ist das mehr als gestern?" belongs to the question before
MOST_NAMED = 3               # devices in the answer to "Was verbraucht am meisten?"
LONG = timedelta(days=62)    # from here on days are read instead of hours
NAMES = {ELECTRICITY: "Stromverbrauch", GRID: "Strom aus dem Netz", FEED_IN: "Einspeisung", SOLAR: "Solarertrag",
         GAS: "Gasverbrauch", WATER: "Wasserverbrauch"}
COSTS = {ELECTRICITY: "Stromkosten", GRID: "Stromkosten", FEED_IN: "Vergütung für die Einspeisung", GAS: "Gaskosten", WATER: "Wasserkosten"}
WHAT = {ELECTRICITY: "kein Strom", GRID: "kein Netzanschluss", FEED_IN: "keine Einspeisung", SOLAR: "keine Solaranlage",
        BATTERY: "keine Batterie", GAS: "kein Gas", WATER: "kein Wasser"}
SOURCE = {ELECTRICITY: ("grid", "solar", "battery", "home"), GRID: ("grid",), FEED_IN: ("grid",), SOLAR: ("solar",),
          BATTERY: ("battery",), GAS: ("gas",), WATER: ("water",)}
DEVICES = {ELECTRICITY: "device_consumption", GAS: "device_consumption_gas", WATER: "device_consumption_water"}
OUT = ("stat_energy_from", "stat_energy_to_home", "stat_energy_to_grid")        # of a battery
INTO = ("stat_energy_to", "stat_energy_from_grid", "stat_energy_from_solar")
UNITS = {"energy": "kWh", "volume": "m³"}
CURRENCY = {"EUR": "Euro", "CHF": "Franken", "USD": "Dollar", "GBP": "Pfund"}
NO_LEVEL = "Der Ladestand der Batterie ist im Energiedashboard nicht eingetragen."
NOT_SET_UP = Refusal("In Home Assistant ist kein Energiedashboard eingerichtet.", "NICHT EINGERICHTET")
SWITCHED_OFF = Refusal("Das Energiedashboard ist in AKUDIKO nicht freigegeben.", "NICHT FREIGEGEBEN")


@dataclass(frozen=True)
class Flows:
    """Statistics that add up to an amount, and those that are taken off again."""
    plus: tuple[str, ...]
    minus: tuple[str, ...] = ()


@dataclass(frozen=True)
class Device:
    statistic: str
    name: str
    inside: str | None       # statistic of a device that contains this one
    rate: str | None


class Energy:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.clock = time.monotonic
        self.last: dict[str, tuple[float, Question]] = {}

    @property
    def released(self) -> bool:
        return self.c.options.get(ENERGY_OPTION, True)

    def available(self) -> bool:
        return self.released and {"energy", "recorder"} <= self.c.hass.config.components

    async def setup(self) -> dict:
        """Settings of the dashboard; empty without any."""
        if not {"energy", "recorder"} <= self.c.hass.config.components:
            return {}
        from homeassistant.components.energy.data import async_get_manager
        return (await async_get_manager(self.c.hass)).data or {}

    # Questions

    async def answer(self, pod: str, text: str) -> str | None:
        """Answer to a fixed question, or None if it is about something else."""
        question = energy_question(text, dt_util.now().date())
        if question is None:
            return None
        if question.follows:
            at, before = self.last.get(pod, (float("-inf"), None))
            if before is None or self.clock() - at > GOES_ON or before.span is None:
                return None
            question = replace(before, against=question.against)
        return await self.ask(pod, question, sure=False)

    async def ask(self, pod: str, question: Question, *, sure: bool = True) -> str | None:
        """Answer in a sentence. Unless the question is surely about the dashboard, None if it does not know the answer."""
        self.c.verify_origin(pod)
        settings = await self.setup()
        sources = [source for source in settings.get("energy_sources") or [] if source["type"] in SOURCE[question.topic]]
        device = self.device(pod, settings, question) if question.device else None
        problem = (SWITCHED_OFF if not self.released else NOT_SET_UP if not settings
                   else f"{plain(question.device).title()} steht nicht im Energiedashboard." if question.device and device is None
                   else f"Im Energiedashboard ist {WHAT[question.topic]} eingerichtet." if not sources and not device and question.kind != TOP
                   else None)
        if problem:
            return problem if sure else None
        if question.kind == NOW:
            if (reply := self.present(question.topic, sources, device)) is not None:
                return reply
            if device is None and question.topic == BATTERY:
                return NO_LEVEL
            question = replace(question, kind=AMOUNT)
        if question.span is None:
            question = replace(question, span=day(dt_util.now().date(), "heute"))
        self.last[pod] = self.clock(), question
        if question.kind == TOP:
            return await self.largest(pod, settings, question)
        if question.topic == BATTERY and device is None:
            return await self.battery(sources, question.span)
        if question.topic == SOLAR and question.span.after > dt_util.now().date() and (
                forecast := await self.forecast(sources, question.span)) is not None:
            if question.span.first > dt_util.now().date():
                return forecast
            return f"{await self.amount(question, sources, device)} {forecast}"
        if question.span.first > dt_util.now().date():
            return "Das liegt in der Zukunft. Dafür gibt es keine Zahlen."
        return await self.amount(question, sources, device)

    async def amount(self, question: Question, sources: list[dict], device: Device | None) -> str:
        """Amount or costs of a period, compared with another one if that was asked."""
        costs, span, against = question.kind == COST, question.span, question.against
        if costs and device:
            return "Kosten einzelner Geräte stehen nicht im Energiedashboard."
        if costs and question.topic not in COSTS:
            return "Dafür stehen im Energiedashboard keine Kosten."
        flows = Flows((device.statistic,)) if device else (self.costs if costs else self.flows)(question.topic, sources)
        if not flows.plus:
            return ("Im Energiedashboard ist dafür kein Preis hinterlegt." if costs
                    else f"Im Energiedashboard ist {WHAT[question.topic]} eingerichtet.")
        # A period that is still running is compared with the same part of the other one.
        running = next((part for part in (span, against) if part and part.running(dt_util.now().date())), None) if against else None
        elapsed = self.elapsed(running) if running and self.alike(span, against) else None
        total, unit = await self.total(flows, span, elapsed)
        head = f"{device.name if device else (COSTS if costs else NAMES)[question.topic]} {self.called(span)}"
        if total is None:
            return f"{head}: Dafür gibt es noch keine Zahlen."

        def spoken(value: float) -> str:
            return self.money(value) if costs else self.spoken(value, unit)
        if against is None:
            return f"{head}: {spoken(total)}."
        other, _ = await self.total(flows, against, elapsed)
        named = f"{against.named} bis zur gleichen Zeit" if elapsed is not None else against.named
        if other is None:
            return f"{head}: {spoken(total)}. {named[:1].upper()}{named[1:]}: Dafür gibt es keine Zahlen."
        change = total - other
        if abs(change) < max(0.005, 0.01 * other):
            return f"{head}: {spoken(total)}, etwa so viel wie {named}."
        share = f" oder {round(abs(change) / other * 100)} Prozent" if other else ""
        return f"{head}: {spoken(total)}. Das sind {spoken(abs(change))}{share} {'mehr' if change > 0 else 'weniger'} als {named}."

    @staticmethod
    def alike(span: Span, other: Span) -> bool:
        """Two days, two weeks and so on; months may differ in length."""
        return span.unit == other.unit and (span.unit != "day" or span.after - span.first == other.after - other.first)

    def elapsed(self, span: Span) -> timedelta:
        """Full hours since the beginning; the present hour has no statistics yet."""
        return dt_util.now().replace(minute=0, second=0, microsecond=0) - self.midnight(span.first)

    async def largest(self, pod: str, settings: dict, question: Question) -> str:
        """The devices with the highest consumption."""
        topic = question.topic if question.topic in DEVICES else ELECTRICITY
        devices = self.devices(pod, settings, topic)
        # A device that contains others is no consumer of its own.
        around = {device.inside for device in devices}
        devices = [device for device in devices if device.statistic not in around]
        if not devices:
            return "Im Energiedashboard sind keine einzelnen Geräte eingetragen."
        found = await self.changes({device.statistic for device in devices}, question.span)
        ranked = sorted(((found[device.statistic], device.name) for device in devices if found.get(device.statistic, 0) > 0), reverse=True)
        units = await self.units({device.statistic for device in devices})
        if not ranked:
            return f"{self.called(question.span)[:1].upper()}{self.called(question.span)[1:]}: Dafür gibt es noch keine Zahlen."
        unit = next(iter(units.values()), "kWh")
        named = listing([f"{name} mit {self.spoken(value, unit)}" for value, name in ranked[:MOST_NAMED]])
        head = "Am meisten verbraucht" if len(ranked) == 1 else "Die größten Verbraucher"
        return f"{head} {self.called(question.span)}: {named}."

    async def battery(self, sources: list[dict], span: Span) -> str:
        parts = []
        for name, keys in (("geladen", INTO), ("entladen", OUT)):
            total, unit = await self.total(Flows(self.statistics(sources, keys)), span)
            if total is not None:
                parts.append(f"{self.spoken(total, unit)} {name}")
        text = f"Batterie {self.called(span)}: {listing(parts) if parts else 'Dafür gibt es noch keine Zahlen'}."
        level = self.level(sources) if span.running(dt_util.now().date()) else None
        return f"{text} Ladestand: {spoken_number(level, 0)} Prozent." if level is not None else text

    # Which statistics belong to a question

    @staticmethod
    def statistics(sources: list[dict], keys: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(dict.fromkeys(source[key] for source in sources for key in keys if source.get(key)))

    def flows(self, topic: str, sources: list[dict]) -> Flows:
        """As the dashboard calculates it: what comes from the grid, the sun and the battery, less what goes back."""
        def of(kind: str, *keys: str) -> tuple[str, ...]:
            return self.statistics([source for source in sources if source["type"] == kind], keys)
        if topic == ELECTRICITY:
            plus = of("grid", "stat_energy_from") + of("solar", "stat_energy_from") + of("battery", *OUT)
            return Flows(plus, of("grid", "stat_energy_to") + of("battery", *INTO)) if plus else Flows(of("home", "stat_energy_to"))
        return Flows(self.statistics(sources, ("stat_energy_to" if topic == FEED_IN else "stat_energy_from",)))

    def costs(self, topic: str, sources: list[dict]) -> Flows:
        """Given costs, or those that Home Assistant calculates from the price."""
        meter, given = ("stat_energy_to", "stat_compensation") if topic == FEED_IN else ("stat_energy_from", "stat_cost")
        calculated = self.c.hass.data.get("energy", {}).get("cost_sensors", {})
        return Flows(tuple(dict.fromkeys(cost for source in sources if source["type"] in ("grid", "gas", "water")
                                         if (cost := source.get(given) or calculated.get(source.get(meter))))))

    def devices(self, pod: str, settings: dict, topic: str) -> list[Device]:
        """Devices that may be named here; those in private quarters only in their own room."""
        return [Device(row["stat_consumption"], plain(row.get("name") or self.name(row["stat_consumption"])),
                       row.get("included_in_stat"), row.get("stat_rate"))
                for row in settings.get(DEVICES[topic]) or [] if self.may_name(pod, row["stat_consumption"])]

    def device(self, pod: str, settings: dict, question: Question) -> Device | None:
        """Device whose name was said."""
        said, best = words(question.device).replace("-", " ").split(), {}
        for device in self.devices(pod, settings, question.topic if question.topic in DEVICES else ELECTRICITY):
            name = words(device.name).replace("-", " ").split()
            if all(any(akin(word, part) for part in name) for word in said):
                best[device] = len(name)
        # The name with the fewest further words is the closest one.
        found = [device for device, length in best.items() if length == min(best.values())]
        return found[0] if len(found) == 1 else None

    async def knows(self, pod: str, question: Question) -> bool:
        """Whether a named device is entered in the dashboard with what was asked; the charge of a device never is."""
        return question.topic != BATTERY and self.device(pod, await self.setup(), question) is not None

    def name(self, statistic: str) -> str:
        state = self.c.hass.states.get(statistic) if valid_entity_id(statistic) else None
        return state.name if state else statistic.rpartition(":")[2].replace("_", " ")

    def may_name(self, pod: str, statistic: str) -> bool:
        options, entity = self.c.options, er.async_get(self.c.hass).async_get(statistic)
        device = dr.async_get(self.c.hass).async_get(entity.device_id) if entity and entity.device_id else None
        areas = {entity.area_id if entity else None, dr.async_get_effective_area_id(self.c.hass, device) if device else None}
        closed = areas & set(options.get("private_areas", []))
        return statistic not in options.get("blocked_entities", []) and closed <= {options["pods"][pod].get("area"), *self.m.own_areas(pod)}

    # Values

    @staticmethod
    def midnight(first: date) -> datetime:
        return dt_util.start_of_local_day(first)

    async def in_recorder(self, function, *arguments, **named):
        from homeassistant.components.recorder import get_instance
        return await get_instance(self.c.hass).async_add_executor_job(partial(function, self.c.hass, *arguments, **named))

    async def changes(self, statistics: set[str], span: Span, elapsed: timedelta | None = None) -> dict[str, float]:
        """Statistic -> increase; without an entry if nothing was recorded."""
        from homeassistant.components.recorder.statistics import statistics_during_period
        first = self.midnight(span.first)
        last = min(self.midnight(span.after), dt_util.now(), *([first + elapsed] if elapsed is not None else []))
        if last <= first or not statistics:
            return {}
        step = "day" if last - first > LONG and elapsed is None else "hour"
        rows = await self.in_recorder(statistics_during_period, dt_util.as_utc(first), dt_util.as_utc(last), statistics, step, UNITS, {"change"})
        return {statistic: sum(values) for statistic, found in rows.items()
                if (values := [row["change"] for row in found if row.get("change") is not None])}

    async def total(self, flows: Flows, span: Span, elapsed: timedelta | None = None) -> tuple[float | None, str]:
        """Sum and unit; None if there are no values yet."""
        found = await self.changes({*flows.plus, *flows.minus}, span, elapsed)
        if not any(statistic in found for statistic in flows.plus):
            return None, ""
        units = await self.units(set(flows.plus))
        unit = next((units[statistic] for statistic in flows.plus if statistic in units), "")
        # Gas in cubic metres and in kilowatt hours cannot be added.
        plus = [found.get(statistic, 0.0) for statistic in flows.plus if units.get(statistic, unit) == unit]
        return max(0.0, sum(plus) - sum(found.get(statistic, 0.0) for statistic in flows.minus)), unit

    async def units(self, statistics: set[str]) -> dict[str, str]:
        from homeassistant.components.recorder.statistics import get_metadata
        found = await self.in_recorder(get_metadata, statistic_ids=statistics)
        return {statistic: UNITS.get(meta.get("unit_class") or "", meta.get("unit_of_measurement") or "")
                for statistic, (_, meta) in found.items()}

    def called(self, span: Span) -> str:
        return f"{span.named} bisher" if span.running(dt_util.now().date()) else span.named

    @staticmethod
    def spoken(value: float, unit: str) -> str:
        """Rounded as people would say it."""
        if unit == "m³" and abs(value) < 1:
            value, unit = value * 1000, "L"
        elif unit == "kWh" and 0 < abs(value) < 0.1:
            value, unit = value * 1000, "Wh"
        digits = 0 if unit in ("L", "Wh", "W", "%") or abs(value) >= 100 else 1 if abs(value) >= 1 else 2
        text = spoken_number(value, digits)
        names = {"kWh": ("Kilowattstunde", "Kilowattstunden"), "Wh": ("Wattstunde", "Wattstunden"), "m³": ("Kubikmeter",) * 2,
                 "L": ("Liter",) * 2, "W": ("Watt",) * 2, "kW": ("Kilowatt",) * 2, "L/min": ("Liter pro Minute",) * 2,
                 "m³/h": ("Kubikmeter pro Stunde",) * 2}
        one, many = names.get(unit, (plain(unit, 20),) * 2)
        return f"{text} {one if text == '1' else many}".rstrip()

    def money(self, value: float) -> str:
        currency = self.c.hass.config.currency
        return f"{value:.2f}".replace(".", ",") + f" {CURRENCY.get(currency, plain(currency, 5))}"

    # Present values

    def rate(self, statistic: str | None) -> tuple[float, str] | None:
        """Value of a sensor for power or flow; power always in watts."""
        state = self.c.hass.states.get(statistic) if statistic and valid_entity_id(statistic) else None
        if state is None or state.state in MISSING or (value := number(state.state)) is None:
            return None
        unit = state.attributes.get("unit_of_measurement") or ""
        factor = {"kW": 1000, "MW": 1_000_000, "mW": 0.001}.get(unit)
        return (value * factor, "W") if factor else (value, unit)

    def level(self, sources: list[dict]) -> float | None:
        """State of charge of all batteries, weighted by their size."""
        found = [(value[0], source.get("capacity") or 1.0) for source in sources if (value := self.rate(source.get("stat_soc")))]
        return sum(value * size for value, size in found) / sum(size for _, size in found) if found else None

    def present(self, topic: str, sources: list[dict], device: Device | None) -> str | None:
        """What is used right now, or None if the dashboard has no sensors for it."""
        if device:
            value = self.rate(device.rate)
            return f"{device.name} gerade: {self.watts(value)}." if value else None
        if topic == BATTERY:
            level = self.level(sources)
            return None if level is None else f"Ladestand der Batterie: {spoken_number(level, 0)} Prozent."
        kinds = {kind: [source for source in sources if source["type"] == kind] for kind in SOURCE[topic]}
        if topic == ELECTRICITY:
            if home := next((value for source in kinds["home"] if (value := self.rate(source.get("stat_rate")))), None):
                return f"Stromverbrauch gerade: {self.watts(home)}."
            sources = kinds["grid"] + kinds["solar"] + kinds["battery"]
        values = [self.rate(source.get("stat_rate")) for source in sources]
        if not values or None in values or len({unit for _, unit in values}) > 1:
            return None
        value, unit = sum(value for value, _ in values), values[0][1]
        if topic in (GRID, FEED_IN):
            # Below zero the house feeds in.
            value = max(0.0, value if topic == GRID else -value)
        return f"{NAMES[topic]} gerade: {self.watts((max(0.0, value), unit))}."

    def watts(self, value: tuple[float, str]) -> str:
        amount, unit = value
        return self.spoken(amount / 1000, "kW") if unit == "W" and abs(amount) >= 10_000 else self.spoken(amount, unit)

    async def forecast(self, sources: list[dict], span: Span) -> str | None:
        """Expected yield of a whole day; None without a forecast."""
        entries = {entry for source in sources for entry in source.get("config_entry_solar_forecast") or []}
        if not entries or (span.after - span.first).days != 1:
            return None
        from homeassistant.components.energy.websocket_api import async_get_energy_platforms
        platforms, total = await async_get_energy_platforms(self.c.hass), None
        for entry_id in entries:
            entry = self.c.hass.config_entries.async_get_entry(entry_id)
            found = await platforms[entry.domain](self.c.hass, entry_id) if entry and entry.domain in platforms else None
            hours = [value for stamp, value in ((found or {}).get("wh_hours") or {}).items()
                     if (at := dt_util.parse_datetime(stamp)) and span.first <= dt_util.as_local(at).date() < span.after]
            if hours:
                total = (total or 0.0) + sum(hours) / 1000
        if total is None:
            return None
        return f"Vorhersage für {span.named}: {self.spoken(total, 'kWh')}."
