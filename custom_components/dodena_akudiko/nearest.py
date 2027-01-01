"""Two AKUDIKOs in one room hear the same wake word: the nearer one answers, the other one stays silent.

Each device says how loud it has heard the word, without the noise before it and without the gain of its
microphone. If both values are alike, the device answers that receives the beacon of a person best, and
without a beacon the one that was first. A device that plays the radio always answers. A device that
gets no decision in time answers itself.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import logging
import math
import time

from homeassistant.core import CALLBACK_TYPE, Event, callback
from homeassistant.helpers.event import async_call_later

from . import voice_log
from .const import NEAREST_ACTION, PRIVATE_NAME, TOGETHER_NAME, WAKE_SWITCH_NAME
from .policy import roommates

_LOGGER = logging.getLogger(__name__)
EVENT = "esphome.akudiko_wake_word"
PATIENCE = 0.2          # seconds in which the other device may report the same word
SAME = 2.0              # seconds in which a later report belongs to the same word
ALIKE = 2.0             # dB; less difference decides nothing


@dataclass
class Call:
    """One spoken wake word in a room."""
    at: float
    levels: dict[str, float | None] = field(default_factory=dict)      # device -> level, in the order of the reports
    answering: str | None = None
    cancel: CALLBACK_TYPE | None = None                                # ends the waiting for the other device


class Nearest:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.clock = time.monotonic
        self.calls: dict[str, Call] = {}           # area -> last wake word

    def clear(self) -> None:
        for call in self.calls.values():
            if call.cancel:
                call.cancel()
        self.calls.clear()

    # Which devices have to ask

    def listens(self, pod: str) -> bool:
        """Whether a device can hear the wake word and takes part."""
        return (self.m.state(pod, "switch", TOGETHER_NAME) in ("on", "off") and self.m.state(pod, "switch", WAKE_SWITCH_NAME) == "on"
                and self.m.state(pod, "switch", PRIVATE_NAME) != "on" and self.m.pod_action(pod, NEAREST_ACTION) is not None)

    async def update(self) -> None:
        """Tell each device whether another one in its room listens at the moment."""
        pods = self.c.options.get("pods", {})
        listening = {pod for pod in pods if roommates(self.c.options, pod) and self.listens(pod)}
        for pod in pods:
            wanted = "on" if pod in listening and listening.intersection(roommates(self.c.options, pod)) else "off"
            if self.m.state(pod, "switch", TOGETHER_NAME) not in ("on", "off") or self.m.state(pod, "switch", TOGETHER_NAME) == wanted:
                continue
            try:
                await self.m.set_pod_entity(pod, "switch", TOGETHER_NAME, f"turn_{wanted}")
            except Exception as err:
                _LOGGER.debug("A device could not be told of the other one: %s", type(err).__name__)

    # Who answers

    @callback
    def heard(self, event: Event) -> None:
        """A device has heard the wake word and waits for the decision."""
        pod = event.data.get("device_id")
        if not self.c.active or pod not in self.c.options.get("pods", {}):
            return
        area, now = self.c.options["pods"][pod].get("area", ""), self.clock()
        call = self.calls.get(area)
        if call is None or now - call.at > SAME:
            call = self.calls[area] = Call(now)
        call.levels[pod] = level_of(event.data.get("level"))
        if call.answering:
            self.tell(pod, pod == call.answering)
        elif {other for other in roommates(self.c.options, pod) if self.listens(other)} <= call.levels.keys():
            self.decide(call)
        elif len(call.levels) == 1:
            call.cancel = async_call_later(self.c.hass, PATIENCE, callback(lambda _now: self.waited(call)))

    @callback
    def waited(self, call: Call) -> None:
        call.cancel = None
        self.decide(call)

    @callback
    def decide(self, call: Call) -> None:
        if call.cancel:
            call.cancel()
            call.cancel = None
        call.answering = self.nearer(call.levels)
        for pod in call.levels:
            self.tell(pod, pod == call.answering)
        if len(call.levels) > 1:
            heard = " und ".join("unbekannt" if level is None else f"{level:.1f} dB" for level in call.levels.values())
            voice_log.write(self.c, call.answering, f"Aktivierungswort an zwei Geräten gehört ({heard}), dieses antwortet")

    def nearer(self, levels: dict[str, float | None]) -> str:
        # The radio is only silent during a dialogue with the device that plays it.
        playing = [pod for pod in levels if self.m.radio.playing(pod)]
        if len(playing) == 1:
            return playing[0]
        first = next(iter(levels))
        ordered = sorted((pod for pod in levels if levels[pod] is not None), key=lambda pod: -levels[pod])
        if len(ordered) == len(levels) and (len(ordered) == 1 or levels[ordered[0]] - levels[ordered[1]] >= ALIKE):
            return ordered[0]
        return self.by_beacon(list(levels)) or first

    def by_beacon(self, pods: list[str]) -> str | None:
        """Device that receives the beacon of the nearest person best."""
        beacons = {label for pod in pods if (label := self.m.crew.closest(pod))}
        received = [(level, pod) for pod in pods for label in beacons if (level := self.m.reference_level(pod, label)) is not None]
        return max(received)[1] if received else None

    def tell(self, pod: str, here: bool) -> None:
        self.c.hass.async_create_task(self.send(pod, here))

    async def send(self, pod: str, here: bool) -> None:
        try:
            await self.m.run_pod_action(pod, NEAREST_ACTION, here=here)
        except Exception as err:
            _LOGGER.debug("The decision did not reach a device: %s", type(err).__name__)


def level_of(value: object) -> float | None:
    try:
        level = float(value)
    except (TypeError, ValueError):
        return None
    return level if math.isfinite(level) else None
