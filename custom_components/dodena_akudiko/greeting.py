"""Greeting by name after a pod has been switched on next to a beacon.

The pod reports a short time window after its start. Within it the persons
whose beacons are nearby are greeted once, through the Assist voice of the pod.
"""
import logging

from homeassistant.util import dt as dt_util

from .anchors import distance
from .const import GREETING_NAME, GREETING_OPEN_NAME
from .crew import CAPTAIN, FIRST_OFFICER
from .tts import voice_is_there

_LOGGER = logging.getLogger(__name__)
NEARBY = 2.0     # metres
RECENT = 15.0    # seconds; excludes own measurements from before the start
# First hour of each greeting; nothing is said from 23 to 5 o'clock.
TITLES = {CAPTAIN: "Captain", FIRST_OFFICER: "Commander"}      # greeted first, in this order
TIMES = ((23, None), (18, "Guten Abend"), (11, "Guten Tag"), (5, "Guten Morgen"), (0, None))


def phrase(hour: int, names: list[str]) -> str | None:
    """Greeting for the hour of the day, or None if nothing is to be said."""
    greeting = next(text for start, text in TIMES if hour >= start)
    if not greeting or not names:
        return None
    return f"{greeting}, {' und '.join(filter(None, (', '.join(names[:-1]), names[-1])))}."


class Greeting:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.running: set[str] = set()

    def check(self, pod) -> None:
        """Called after every measurement of a pod."""
        if pod in self.running or self.m.state(pod, "binary_sensor", GREETING_OPEN_NAME) != "on":
            return
        text = phrase(dt_util.now().hour, self.names(pod))
        # After a restart of Home Assistant the speech output takes longer than the beacons. Every start allows only one try,
        # so the next measurement asks again.
        if text and self.can_speak(pod):
            self.running.add(pod)
            self.c.hass.async_create_task(self.speak(pod, text))

    def names(self, pod) -> list[str]:
        """Persons within reach of this pod and not closer to another one, those with a rank first."""
        titles = {label: title for rank, title in reversed(TITLES.items()) for label in self.m.crew.members((rank,))}
        names, options, now = [], self.c.options, self.m.anchors.clock()
        beacons = options.get("beacons", {})
        for label in sorted(self.m.movement.current(beacons)):
            config = beacons[label]
            if not config.get("consent"):
                continue
            samples = {s.anchor: s for s in self.m.anchors.fresh(label) if s.anchor in options["pods"]}
            own = samples.get(pod)
            if own is None or now - own.received > RECENT:
                continue
            level = own.rssi + own.offset
            if (level >= max(s.rssi + s.offset for s in samples.values())
                    and distance(level, config["reference"], config["exponent"]) <= NEARBY):
                name = titles.get(label) or self.m.presence.person_name(label) or label
                if name not in names:
                    names.append(name)
        order = list(TITLES.values())
        return sorted(names, key=lambda name: order.index(name) if name in order else len(order))

    async def speak(self, pod, text) -> None:
        try:
            satellite = self.satellite(pod)
            if satellite is None or not self.m.quiet(pod):
                return
            # Closes the window and selects the greeting volume.
            await self.m.set_pod_entity(pod, "button", GREETING_NAME, "press")
            await self.c.hass.services.async_call(
                "assist_satellite", "announce",
                {"entity_id": satellite, "message": self.m.spoken(text), "preannounce": False}, blocking=True)
        except Exception as err:
            _LOGGER.warning("Greeting could not be played: %s", type(err).__name__)
        finally:
            self.running.discard(pod)

    def can_speak(self, pod) -> bool:
        pipeline = self.m.filter_comparison.pipeline(pod)
        return pipeline is None or voice_is_there(self.c.hass, self.c.options, pipeline.tts_engine)

    def satellite(self, pod) -> str | None:
        """Assist entity of the pod, unless it is busy or unreachable."""
        from homeassistant.helpers import entity_registry as er
        for entity in er.async_entries_for_device(er.async_get(self.c.hass), pod):
            if entity.domain == "assist_satellite" and entity.platform == "esphome" and not entity.disabled_by:
                state = self.c.hass.states.get(entity.entity_id)
                return entity.entity_id if state and state.state == "idle" else None
        return None
