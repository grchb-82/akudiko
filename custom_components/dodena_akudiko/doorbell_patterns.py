"""Patterns of the doorbell: one device learns it, and the integration hands its pattern to the others.

A pattern contains the spectrum and the course of the loudness, but no recording, see doorbell_sound.h of
the firmware. A device that has learnt the doorbell itself keeps its own pattern. The devices
report what they have in a text, and everything that differs from the options is sent to them.
"""
from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass
import re
import time

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN, DOORBELL_STATE_NAME, TRANSFER_ACTION
from .policy import Denied
from .wake_word import PATTERN, TICKET

STORE_VERSION, STORE_KEY = 1, f"{DOMAIN}.doorbell"
STEPS, STEP_BYTES, HEAD_BYTES = 40, 33, 7
PATTERN_BYTES = HEAD_BYTES + STEPS * STEP_BYTES
TO_US, TO_DEVICE = 0, 1                 # numbers of a transfer
RETRY = 60.0                            # seconds until the same is sent to a device again
NOTHING = "-"
STATE = re.compile(r"([01])\|([0-9a-f]{8}|-)\|([0-9a-f]{8}|-)\|(\d)\|([01])\|(\d+)([-kan])")


def store(hass) -> Store:
    return Store(hass, STORE_VERSION, STORE_KEY)


@dataclass(frozen=True)
class Known:
    """What a device knows, see doorbell_memory.h."""
    listens: bool
    own: str               # name of the pattern that it has learnt itself
    shared: str            # name of the pattern of another device
    mistakes: int
    paused: bool
    answers: int           # changes when something was called a mistake
    answer: str            # "k" kept, "a" too much like the doorbell, "n" nothing heard

    @property
    def able(self) -> bool:
        return self.listens and not self.paused and (self.own, self.shared) != (NOTHING, NOTHING)


def known(text: str) -> Known | None:
    found = STATE.fullmatch(text)
    if not found:
        return None
    listens, own, shared, mistakes, paused, answers, answer = found.groups()
    return Known(listens == "1", own, shared, int(mistakes), paused == "1", int(answers), answer)


def valid(pattern: bytes) -> bool:
    return len(pattern) == PATTERN_BYTES and 4 <= pattern[0] <= STEPS and pattern[1] > 0


def mark(pattern: bytes) -> str:
    """Name of a pattern, as the devices calculate it (FNV-1a)."""
    value = 2166136261
    for byte in pattern:
        value = (value ^ byte) * 16777619 & 0xFFFFFFFF
    return f"{max(1, value):08x}"


class Patterns:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.clock = time.monotonic
        self.store: Store | None = None               # once it has been read
        self.learnt: dict[str, tuple[bytes, str]] = {}          # device -> its own pattern and when it came
        self.sent: dict[str, tuple[str, float]] = {}            # device -> last order and its time

    def known(self, pod: str) -> Known | None:
        """None with a firmware up to 0.7.10, or if a device is offline."""
        return known(self.m.state(pod, "sensor", DOORBELL_STATE_NAME))

    def supported(self, pod: str) -> bool:
        return self.m.offers(pod, "sensor", DOORBELL_STATE_NAME)

    async def load(self) -> None:
        if self.store is not None:
            return
        self.store = store(self.c.hass)
        for pod, row in ((await self.store.async_load()) or {}).get("patterns", {}).items():
            try:
                pattern = base64.b64decode(row["data"], validate=True)
            except (KeyError, TypeError, binascii.Error):
                continue
            if valid(pattern):
                self.learnt.setdefault(pod, (pattern, str(row.get("at") or "")))

    async def save(self) -> None:
        await self.store.async_save({"patterns": {
            pod: {"data": base64.b64encode(pattern).decode(), "at": at} for pod, (pattern, at) in self.learnt.items()}})

    def source(self, chosen: str) -> str | None:
        """Device whose pattern the others get: the chosen one, otherwise the one that has learnt first."""
        if chosen in self.learnt:
            return chosen
        return min(self.learnt, key=lambda pod: (self.learnt[pod][1], pod), default=None)

    async def update(self, listeners: list[str], chosen: str) -> None:
        """Compare what the devices report with what they shall have."""
        await self.load()
        pods = {pod: found for pod in self.c.options.get("pods", {}) if (found := self.known(pod))}
        # A pattern that was deleted at its device, or whose device was removed, is not handed out any more.
        gone = [pod for pod in self.learnt if pod not in self.c.options.get("pods", {}) or pod in pods and pods[pod].own == NOTHING]
        for pod in gone:
            del self.learnt[pod]
        if gone:
            await self.save()
        source = self.source(chosen)
        for pod, found in pods.items():
            shared = mark(self.learnt[source][0]) if source and source != pod else NOTHING
            missing = found.own != NOTHING and (pod not in self.learnt or mark(self.learnt[pod][0]) != found.own)
            if (found.listens, found.shared) != (pod in listeners, shared) or missing:
                await self.order(pod, f"sync,{int(pod in listeners)},{shared},{int(missing)}")

    async def order(self, pod: str, info: str) -> None:
        """Send an order that needs a transfer; the device fetches or sends its pattern."""
        last, now = self.sent.get(pod), self.clock()
        if last and last[0] == info and now - last[1] < RETRY or self.m.wake_word.expected(pod):
            return
        self.sent[pod] = info, now

        async def transfer(number: int, content: bytes) -> bytes:
            return await self.transfer(pod, number, content)
        await self.m.wake_word.invite(pod, PATTERN, TICKET, info, play=transfer)

    async def tell(self, pod: str, info: str) -> bool:
        """Send an order without a transfer. False if the device cannot be reached or is too old for it."""
        if not self.supported(pod):
            return False
        try:
            await self.m.run_pod_action(pod, TRANSFER_ACTION, kind=chr(PATTERN), host="", port=0, key="", info=info)
        except (Denied, HomeAssistantError, TimeoutError):
            return False
        return True

    async def transfer(self, pod: str, number: int, content: bytes) -> bytes:
        if number == TO_US:
            if not valid(content):
                return b"\x00"
            self.learnt[pod] = content, dt_util.utcnow().isoformat()
            await self.save()
            return b"\x01"
        source = self.source(self.m.doorbell.settings()["pattern"])
        if number != TO_DEVICE or content or source in (None, pod):
            raise ValueError("no pattern for this device")
        return self.learnt[source][0]
