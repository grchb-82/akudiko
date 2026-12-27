"""What a reminder can wait for: the state of a released entity, or the arrival or departure of a person."""
from __future__ import annotations

from dataclasses import replace
import time

from homeassistant.core import State
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.translation import async_translate_state

from .crew import NO_BEACON
from .dodena.values import MISSING, amount, number, plain
from .policy import Denied, authorize
from .private_talk import RESTRICTED
from .refusal import Refusal

STATE, CHANGE, ABOVE, BELOW, ARRIVES, LEAVES = "state", "change", "above", "below", "arrives", "leaves"
HOLD = 60.0       # seconds a value must stay beyond its limit; a washing machine pauses now and then
MYSELF = {"ich", "mich", "mir", "me", "i", "self", "user"}
NOT_YOURSELF = Refusal("Wenn du gehst, erreiche ich dich nicht mehr.", "NICHT MÖGLICH")
UNSURE = "Ich kann gerade nicht feststellen, ob {} zu Hause ist."


class Conditions:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.clock = time.monotonic
        self.beyond: dict[str, float] = {}       # reminder -> since when its limit is exceeded

    # New conditions; a string is the answer if none was created

    def of_entity(self, pod: str, args: dict) -> dict | str:
        """Condition of one entity that may be read at the device without any code."""
        entity_id = args["entity_id"]
        state = self.c.require(pod, entity_id, write=False)
        if not self.readable_at(pod, entity_id):
            # Such values belong to one person, the announcement is heard by everybody.
            return Refusal("Persönliche Werte kann ich nicht ansagen.", "NICHT MÖGLICH")
        if args.get("changes"):
            return {"kind": CHANGE, "entity_id": entity_id, "value": state.state}
        for kind in (ABOVE, BELOW):
            if args.get(kind) is not None:
                if number(state.state) is None:
                    raise Denied("invalid number")
                return {"kind": kind, "entity_id": entity_id, "value": float(args[kind])}
        if not (wanted := (args.get("state") or "").strip()):
            raise Denied("value missing")
        choices = self.choices(state)
        found = next((choice for choice in choices
                      if wanted.casefold() in (choice.casefold(), self.shown(state, choice).casefold())), None)
        if choices and found is None:
            return {"unknown": choices}
        return {"kind": STATE, "entity_id": entity_id, "value": found or plain(wanted)}

    def of_person(self, pod: str, name: str, arrives: bool) -> dict | str:
        own = name.strip().casefold() in MYSELF
        label = self.m.crew.closest(pod) if own else self.m.location.beacon_of(pod, name)
        if label is None:
            return NO_BEACON if own else Refusal(f"Ich kenne {plain(name).title()} nicht.", "UNBEKANNT")
        person = self.m.presence.person_name(label) or label
        own = own or label == self.m.crew.closest(pod)
        if own and not arrives:
            return NOT_YOURSELF
        if self.home(person) is None:
            return Refusal(UNSURE.format("jemand" if own else plain(person)), "KEIN BEACON")
        # Somebody who is at home has to leave before he can arrive.
        return {"kind": ARRIVES if arrives else LEAVES, "person": person, "own": own, "armed": not own}

    @staticmethod
    def choices(state: State) -> list[str]:
        """States an entity can have, if they are known."""
        if state.domain in ("binary_sensor", "switch", "light", "input_boolean"):
            return ["on", "off"]
        values = state.attributes.get("hvac_modes" if state.domain == "climate" else "options")
        return [value for value in values if isinstance(value, str)] if isinstance(values, (list, tuple)) else []

    def readable_at(self, pod: str, entity_id: str) -> bool:
        """Whether everybody at a device may hear the state, now and later."""
        try:
            # A device that is switched off for a moment is still released.
            target = replace(self.c.target(entity_id), available=True)
            authorize(self.c.options, pod, target, write=False)
        except Denied:
            return False
        return target.platform not in RESTRICTED

    # Now

    def home(self, person: str) -> bool | None:
        """Whether somebody is at home; None if nothing is known."""
        labels = self.m.calls.persons().get(person, [])
        if any(self.m.anchors.fresh(label) for label in self.m.movement.current(labels)):
            return True
        known = {self.m.presence.whereabouts(label) for label in labels} - {None}
        return "zuhause" in known if known else None

    def met(self, key: str, condition: dict, state: State | None = None) -> bool:
        """Whether a condition is fulfilled. Notes whether a person has left the house in the meantime."""
        kind = condition["kind"]
        if kind in (ARRIVES, LEAVES):
            home = self.home(condition["person"])
            if home is None:
                return False
            if kind == ARRIVES and not home:
                condition["armed"] = True
            return home == (kind == ARRIVES) and condition["armed"]
        state = state or self.c.hass.states.get(condition["entity_id"])
        if state is None or state.state in MISSING:
            return False
        if kind == CHANGE:
            return state.state != condition["value"] and condition["value"] not in MISSING
        if kind == STATE:
            return state.state.casefold() == condition["value"].casefold()
        value = number(state.state)
        if value is None or not (value > condition["value"] if kind == ABOVE else value < condition["value"]):
            self.beyond.pop(key, None)
            return False
        return self.clock() - self.beyond.setdefault(key, self.clock()) >= HOLD

    def already(self, condition: dict) -> bool:
        """A limit counts at once here, because the user hears the present value."""
        if condition["kind"] in (ABOVE, BELOW):
            value = number(self.c.hass.states.get(condition["entity_id"]).state)
            return value > condition["value"] if condition["kind"] == ABOVE else value < condition["value"]
        return condition["kind"] != CHANGE and self.met("", condition)

    # Words

    def shown(self, state: State, value: str) -> str:
        """A state in the language of Home Assistant, a number with its unit."""
        if number(value) is not None:
            return amount(value, state.attributes.get("unit_of_measurement"))
        entity = er.async_get(self.c.hass).async_get(state.entity_id)
        return plain(async_translate_state(self.c.hass, value, state.domain, entity.platform if entity else None,
                                           entity.translation_key if entity else None, state.attributes.get("device_class")))

    def clause(self, condition: dict) -> str:
        """Subordinate clause after "sobald", made from what is really watched."""
        kind = condition["kind"]
        if kind in (ARRIVES, LEAVES):
            if condition["own"]:
                return "du nach Hause kommst"
            return f"{plain(condition['person'])} {'nach Hause kommt' if kind == ARRIVES else 'das Haus verlässt'}"
        state = self.c.hass.states.get(condition["entity_id"])
        if state is None:
            return "ein Gerät sich meldet, das es nicht mehr gibt"
        name = plain(state.name)
        if kind == CHANGE:
            return f"sich {name} ändert"
        value = self.shown(state, str(condition["value"]))
        return f"{name} auf {value} wechselt" if kind == STATE else f"{name} {'über' if kind == ABOVE else 'unter'} {value} liegt"

    def news(self, condition: dict) -> str:
        """What has happened, as a sentence; empty if the reason of the reminder says enough."""
        kind = condition["kind"]
        if kind in (ARRIVES, LEAVES):
            return "" if condition["own"] else f"{plain(condition['person'])} ist {'zu Hause' if kind == ARRIVES else 'unterwegs'}."
        state = self.c.hass.states.get(condition["entity_id"])
        return f"{plain(state.name)}: {self.shown(state, state.state)}." if state else ""
