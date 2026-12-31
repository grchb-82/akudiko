"""A radio on another player becomes quieter while somebody talks to the device.

Its own radio the device silences itself. For another player it tells when a dialogue begins and ends.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging

from homeassistant.exceptions import HomeAssistantError

_LOGGER = logging.getLogger(__name__)
SHARE = 0.3             # part of the volume that is left
LONGEST = 120.0         # seconds; then it gets louder again even if the device says nothing
TOLERANCE = 0.03        # players round their volume


@dataclass
class Lowered:
    player: str
    before: float       # volume to which it returns
    now: float
    task: asyncio.Task


class Courtesy:
    def __init__(self, radio):
        self.radio = radio
        self.hass = radio.c.hass
        self.lowered: dict[str, Lowered] = {}

    def level(self, player: str | None) -> float | None:
        state = self.hass.states.get(player or "")
        level = state.attributes.get("volume_level") if state else None
        return level if isinstance(level, (int, float)) else None

    async def begin(self, pod: str) -> None:
        """Somebody talks to the device. Only its own radio becomes quieter, not a film, for example."""
        player = self.radio.elsewhere.get(pod)
        level = self.level(player)
        if pod not in self.radio.on or pod in self.lowered or not level:
            return
        quiet = round(level * SHARE, 2)
        self.lowered[pod] = Lowered(player, level, quiet, self.hass.async_create_background_task(self.wait(pod), "AKUDIKO radio volume"))
        await self.set(player, quiet)

    async def wait(self, pod: str) -> None:
        await asyncio.sleep(LONGEST)
        await self.end(pod)

    async def end(self, pod: str) -> None:
        if (item := self.lowered.pop(pod, None)) is None:
            return
        if item.task is not asyncio.current_task():
            item.task.cancel()
        level = self.level(item.player)
        # Somebody has chosen another volume in the meantime.
        if level is None or all(abs(level - known) > TOLERANCE for known in (item.now, item.before)):
            return
        await self.set(item.player, item.before)

    async def set(self, player: str, level: float) -> None:
        try:
            await self.radio.call(player, "volume_set", volume_level=level)
        except (HomeAssistantError, TimeoutError) as err:
            _LOGGER.warning("The volume of the radio could not be changed: %s", type(err).__name__)

    def clear(self) -> None:
        for pod in list(self.lowered):
            self.hass.async_create_task(self.end(pod))
