"""Voice calls between two pods.

The integration only sets a call up: both pods get the address of the other one
and a key that is valid for this call. Speech goes directly from pod to pod and
only after the called pod has accepted; the integration never receives audio.
"""
import asyncio
import ipaddress
import logging
import secrets

from homeassistant.helpers import area_registry as ar

from .const import CALL_ACTION, IP_NAME

_LOGGER = logging.getLogger(__name__)
# The requesting pod first finishes the spoken request.
START_DELAY = 0.5


class Calls:
    def __init__(self, management):
        self.m = management
        self.c = management.c

    def place(self, origin: str, name: str) -> str | None:
        """Start a call to a person or a room. Returns the reason if that is not possible."""
        self.c.verify_origin(origin)
        label, target = self.target(name)
        if label is None:
            return f"Ich kenne {name.title()} nicht."
        if target is None:
            return f"{label} ist gerade an keinem AKUDIKO erreichbar."
        if target == origin:
            return f"{label} ist hier an diesem AKUDIKO."
        ends = {pod: (self.address(pod), self.action(pod)) for pod in (origin, target)}
        if not all(ends[origin]):
            return "Dieser AKUDIKO kann noch keine Anrufe."
        if not all(ends[target]) or not self.m.quiet(target):
            return f"{label} ist gerade nicht erreichbar."
        self.c.hass.async_create_task(self.start(origin, target, ends, self.caller_name(origin), label))
        return None

    async def start(self, origin, target, ends, caller_name, target_name) -> None:
        key = secrets.token_hex(16)
        await asyncio.sleep(START_DELAY)
        try:
            # The called pod first, so that it listens when the caller begins.
            for pod, caller, peer, name in ((target, False, origin, caller_name),
                                            (origin, True, target, target_name)):
                async with asyncio.timeout(3):
                    await self.c.hass.services.async_call(
                        "esphome", ends[pod][1],
                        {"caller": caller, "peer": ends[peer][0], "name": name, "key": key}, blocking=True)
        except Exception as err:  # the pods end a half opened call by themselves
            _LOGGER.warning("Call could not be started: %s", type(err).__name__)

    def address(self, pod) -> str | None:
        """IPv4 address of a pod within the home network."""
        try:
            address = ipaddress.IPv4Address(self.m.state(pod, "sensor", IP_NAME))
        except ValueError:
            return None
        return str(address) if address.is_private else None

    def action(self, pod) -> str | None:
        """Name of the ESPHome action of a pod that opens a call."""
        return self.m.pod_action(pod, CALL_ACTION)

    def person(self, name: str) -> str | None:
        """Known person of a spoken title, name or first name."""
        wanted, persons = name.strip().casefold(), self.persons()
        titled = self.m.crew.by_title(wanted)
        found = ([person for person, labels in persons.items() if titled.intersection(labels)]
                 or [person for person in persons if person.casefold() == wanted]
                 or [person for person in persons if person.casefold().split()[:1] == [wanted]])
        return found[0] if len(found) == 1 else None

    def target(self, name: str) -> tuple[str | None, str | None]:
        """Name and pod for a spoken person or room; (None, None) if unknown."""
        if person := self.person(name):
            return person, self.pod_next_to(self.persons()[person])
        wanted = name.strip().casefold()
        areas = ar.async_get(self.c.hass)
        # Of two devices in a room one that can be reached rings.
        for pod in sorted(self.c.options.get("pods", {}), key=lambda pod: (self.address(pod) is None, pod)):
            area = areas.async_get_area(self.c.options["pods"][pod].get("area", ""))
            if area and area.name.strip().casefold() == wanted:
                return area.name, pod
        # A surname is often misheard; the first name is enough if only one person has it.
        first = wanted.split()[:1]
        found = [person for person in self.persons() if person.casefold().split()[:1] == first]
        return (found[0], self.pod_next_to(self.persons()[found[0]])) if len(found) == 1 else (None, None)

    def persons(self) -> dict[str, list[str]]:
        """Persons, or beacons without a person, with their consented beacons."""
        persons: dict[str, list[str]] = {}
        for label, config in sorted(self.c.options.get("beacons", {}).items()):
            if config.get("consent"):
                persons.setdefault(self.m.presence.person_name(label) or label, []).append(label)
        return persons

    def pod_next_to(self, labels) -> str | None:
        """Pod that receives one of these beacons strongest, otherwise the one that received it last."""
        return self.strongest(labels) or self.m.anchors.latest_anchor(self.m.movement.current(labels), self.c.options.get("pods", {}))

    def strongest(self, labels) -> str | None:
        """Pod that receives one of these beacons strongest at the moment."""
        levels = {}
        for label in self.m.movement.current(labels):
            for sample in self.m.anchors.fresh(label):
                if sample.anchor in self.c.options.get("pods", {}):
                    level = sample.rssi + sample.offset
                    levels[sample.anchor] = max(level, levels.get(sample.anchor, level))
        return max(levels, key=levels.get, default=None)

    def known(self, name: str) -> bool:
        """Whether a spoken name is a person or a room."""
        return self.target(name)[0] is not None

    def caller_name(self, pod) -> str:
        """Person closest to the calling pod, otherwise the room of the pod."""
        closest = None
        for name, labels in self.persons().items():
            for label in self.m.movement.current(labels):
                for sample in self.m.anchors.fresh(label):
                    level = sample.rssi + sample.offset
                    if sample.anchor == pod and (closest is None or level > closest[0]):
                        closest = level, name
        if closest:
            return closest[1]
        area = ar.async_get(self.c.hass).async_get_area(self.c.verify_origin(pod))
        return area.name if area else "AKUDIKO"
