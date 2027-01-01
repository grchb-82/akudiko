"""Values of a car that another integration has brought to Home Assistant."""
from __future__ import annotations

import re
import time

from homeassistant.core import State
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .car_sentences import BATTERY, FAULT, RANGE, is_short, names_car, topic
from .dodena.values import MISSING, listing, number, plain, readable
from .policy import Denied
from .refusal import Refusal, refusal
from .sentences import words

PLATFORMS = frozenset({
    "nissan_connect", "nissan_leaf", "renault", "tesla_fleet", "teslemetry", "tessie", "tesla_custom", "volkswagencarnet", "volkswagen_we_connect_id",
    "myskoda", "skodaconnect", "cupra_we_connect", "audiconnect", "bmw_connected_drive", "cardata", "mbapi2020", "volvo", "volvo2mqtt", "polestar_api",
    "kia_uvo", "fordpass", "stellantis_vehicles", "psa_car_controller", "smarthashtag", "toyota", "subaru", "mazda", "saic", "mg_saic", "byd_vehicle",
    "starline", "carconnectivity"})
OWN_NAME = re.compile(r"\b(?:auto|wagen|pkw)\b")
CHARGE = re.compile(r"batterie|akku|battery|ladestand|ladezustand|\bsoc\b|charge level")
NO_CHARGE = re.compile(r"gesund|health|\bsoh\b|limit|ziel|target|12 ?v|starter|temperatur|kapazität|capacity")
DISTANCE = re.compile(r"reichweite|range|autonomie")
TROUBLE = re.compile(r"fehler|störung|warn|malfunction|error|fault|problem")
FINE = frozenset({"0", "off", "ok", "none", "keine", "kein", "normal", "false", "nein", "no"})
FOLLOW_UP = 60.0           # seconds in which "vom Nissan Leaf" belongs to the question before
# What the administrator can change; other reasons stay a secret.
OPEN_REASONS = frozenset({"target area missing", "unclassified target", "target not approved", "conflicting area assignment"})
WHAT = {BATTERY: "Den Ladestand", RANGE: "Die Reichweite", FAULT: "Fehler"}


class Car:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.clock = time.monotonic
        self.asked: dict[str, tuple[str, float]] = {}       # device -> topic of the last question and its time

    def cars(self) -> dict[str, tuple[str, list]]:
        """Key of every car -> its name and its entities."""
        devices, found = dr.async_get(self.c.hass), {}
        for entity in er.async_get(self.c.hass).entities.values():
            if entity.domain not in ("sensor", "binary_sensor") or entity.disabled_by or self.c.hass.states.get(entity.entity_id) is None:
                continue
            device = devices.async_get(entity.device_id) if entity.device_id else None
            title = (device.name_by_user or device.name or "") if device else ""
            by_alias = any(OWN_NAME.search(words(name)) for name in self.m.scope.titles(entity))
            if entity.platform in PLATFORMS or OWN_NAME.search(words(title)) or by_alias:
                found.setdefault(entity.device_id or "", (plain(title), []))[1].append(entity)
        return found

    def kind(self, entity, state: State) -> str | None:
        """What an entity of a car says."""
        name, unit = words(" ".join(self.m.scope.titles(entity))), state.attributes.get("unit_of_measurement")
        device_class = state.attributes.get("device_class")
        if entity.domain == "binary_sensor":
            return FAULT if device_class == "problem" or device_class is None and TROUBLE.search(name) else None
        if unit == "%" and (device_class == "battery" or CHARGE.search(name)) and not NO_CHARGE.search(name):
            return BATTERY
        if DISTANCE.search(name) and (unit in ("km", "mi", "m") or unit is None and number(state.state) is None):
            return RANGE
        return FAULT if TROUBLE.search(name) else None

    def answer(self, pod: str, text: str) -> str | None:
        """Answer in a sentence, or None if the question is not about a car."""
        before, at = self.asked.pop(pod, ("", 0.0))
        wanted = topic(text)
        if wanted:
            self.asked[pod] = wanted, self.clock()
        cars = self.cars() if wanted or before else {}
        if not cars:
            return None
        known = {word for name, _ in cars.values() for word in words(name).split() if len(word) > 2 and not word.isdigit()}
        named = names_car(text, known)
        if wanted is None and named and is_short(text) and self.clock() - at <= FOLLOW_UP:
            wanted = before                                 # "Nein, vom Nissan Leaf"
        # Only a car has a range; a battery can be in every device.
        if wanted is None or not named and wanted != RANGE:
            return None
        self.c.verify_origin(pod)
        said = set(words(text).replace("-", " ").split())
        chosen = [car for car in cars.values() if said & set(words(car[0]).split())] or list(cars.values())
        answers = [reply for name, entities in chosen if (reply := self.told(pod, wanted, name if len(chosen) > 1 else "", entities))]
        if answers:
            return " ".join(answers)
        # Without a word for a car this may be about something else.
        return Refusal(f"{WHAT[wanted]} übermittelt das Auto nicht an Home Assistant.", "KEINE DATEN") if named else None

    def told(self, pod: str, wanted: str, name: str, entities: list) -> str | None:
        """One car; None if it does not know the value."""
        found, problem = [], None
        for entity in entities:
            state = self.c.hass.states.get(entity.entity_id)
            if self.kind(entity, state) != wanted:
                continue
            if self.m.personal_reminders.conditions.readable_at(pod, entity.entity_id):
                found.append(state)
                continue
            try:
                self.c.require(pod, entity.entity_id, write=False)
            except Denied as err:
                problem = problem or str(err) in OPEN_REASONS and refusal(plain(state.name), err) or None
        if not found:
            return problem
        car = name or "das Auto"
        values = [state for state in found if state.state not in MISSING]
        if not values:
            what = {BATTERY: f"Der Ladestand für {car}", RANGE: f"Die Reichweite für {car}", FAULT: f"Der Zustand für {car}"}[wanted]
            return f"{what} ist gerade nicht bekannt."
        start = f"{car[0].upper()}{car[1:]}"
        if wanted == BATTERY:
            return f"{start} ist zu {readable(values[0])} geladen."
        if wanted == RANGE:
            if len({state.state for state in values}) == 1:
                return f"Die Reichweite für {car} beträgt {readable(values[0])}."
            return " ".join(f"{plain(state.name)}: {readable(state)}." for state in values)
        faults = [state for state in values if state.state.casefold() not in FINE]
        if not faults:
            return f"Nein, {car} meldet keinen Fehler."
        return f"Ja, {car} meldet: {listing([plain(state.name) if state.state == 'on' else f'{plain(state.name)} {readable(state)}' for state in faults])}."
