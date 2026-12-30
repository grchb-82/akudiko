"""Which beacon of a person counts: the one that has really moved last.

Somebody with several beacons carries one of them, the others lie around. Beacons do not report
movements, so a movement is concluded from the levels at the anchors. They vary even without any
movement, and a person who walks past changes them as well. A change therefore has to be clear and
to be measured twice, and another beacon takes over only if the present one has been still meanwhile.
Which beacon counts survives a restart of Home Assistant.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from homeassistant.helpers.storage import Store

from .const import DOMAIN

STORE_VERSION, STORE_KEY = 1, f"{DOMAIN}.movement"
SAVE_DELAY = 5.0      # seconds; several changes are written once
CLEAR = 12.0          # dB at one anchor
SLIGHT = 8.0          # dB at two anchors at the same time
CONFIRMED = 2         # measurements of an anchor in a row
PACE = 25.0           # seconds between two measurements that count; most anchors measure more often
LEARNING = 180.0      # seconds after the first reception in which further anchors only complete the picture
SETTLING = 0.1        # share of a new measurement in the levels of a beacon that lies still
UNHEARD = -95.0       # dBm; level that is assumed for an anchor that did not receive the beacon before
STILL = 60.0          # seconds the present beacon must have been still before another one takes over


def store(hass) -> Store:
    return Store(hass, STORE_VERSION, STORE_KEY)


@dataclass
class Rest:
    """Levels at the place where a beacon lies."""
    since: float
    levels: dict[str, float] = field(default_factory=dict)
    seen: dict[str, float] = field(default_factory=dict)       # anchor -> time of its last measurement
    doubts: dict[str, int] = field(default_factory=dict)       # anchor -> deviating measurements in a row


class Movement:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.rests: dict[str, Rest] = {}
        self.moved: dict[str, float] = {}         # beacon -> time of its last movement
        self.active: dict[str, str] = {}          # person -> beacon that counts
        self.store: Store | None = None           # once it has been read

    async def load(self) -> None:
        """Take over which beacons counted before the restart."""
        if self.store is None:
            self.store = store(self.c.hass)
            stored = await self.store.async_load() or {}
            self.active = stored.get("active", {}) | self.active

    def update(self) -> None:
        """Evaluate the new measurements."""
        labels = [label for label, config in self.c.options.get("beacons", {}).items() if config.get("consent")]
        for known in (self.rests, self.moved):
            for label in known.keys() - set(labels):
                del known[label]
        now = self.m.anchors.clock()
        for label in labels:
            if self.has_moved(label, now):
                self.moved[label] = now
        self.choose(self.persons(labels))

    def has_moved(self, label: str, now: float) -> bool:
        rest = self.rests.setdefault(label, Rest(now))
        shifts: dict[str, float] = {}
        levels: dict[str, float] = {}
        for sample in self.m.anchors.fresh(label):
            # The mean alone reacts slowly, a single scan is not reliable.
            level = levels[sample.anchor] = (sample.mean + sample.rssi) / 2 + sample.offset
            fresh = sample.received - rest.seen.get(sample.anchor, float("-inf")) >= PACE
            if fresh:
                rest.seen[sample.anchor] = sample.received
            if sample.anchor not in rest.levels:
                rest.levels[sample.anchor] = level if now - rest.since <= LEARNING else UNHEARD
            shift = abs(level - rest.levels[sample.anchor])
            if fresh:
                rest.doubts[sample.anchor] = rest.doubts.get(sample.anchor, 0) + 1 if shift >= SLIGHT else 0
            if rest.doubts.get(sample.anchor, 0) >= CONFIRMED:
                shifts[sample.anchor] = shift
            elif fresh:
                # While the beacon lies still, the picture becomes more exact and follows slow changes.
                rest.levels[sample.anchor] += SETTLING * (level - rest.levels[sample.anchor])
        if not shifts or max(shifts.values()) < CLEAR and len(shifts) < 2:
            return False
        rest.levels |= levels
        rest.doubts.clear()
        return True

    def persons(self, labels) -> dict[str, list[str]]:
        """Beacons by person; a beacon without a person stands for itself."""
        groups: dict[str, list[str]] = {}
        for label in labels:
            groups.setdefault(self.m.presence.person(label) or label, []).append(label)
        return groups

    def choose(self, groups: dict[str, list[str]]) -> None:
        before = dict(self.active)
        self.active = {person: label for person, label in self.active.items()
                       if label in groups.get(person, []) or self.awaited(person, label)}
        for person, labels in groups.items():
            moved = [label for label in labels if label in self.moved]
            if not moved:
                continue
            latest, present = max(moved, key=self.moved.get), self.active.get(person)
            if present is None or self.moved[latest] - self.moved.get(present, float("-inf")) >= STILL:
                self.active[person] = latest
        if self.store and self.active != before:
            self.store.async_delay_save(lambda: {"active": self.active}, SAVE_DELAY)

    def awaited(self, person: str, label: str) -> bool:
        """Shortly after a start the persons do not exist yet; their beacons are kept."""
        registered = self.c.options.get("beacons", {}).get(label, {}).get("consent")
        return bool(registered) and person.startswith("person.") and self.c.hass.states.get(person) is None

    def current(self, labels) -> list[str]:
        """The beacons that count: of every person the one moved last, or all as long as none has moved."""
        result = []
        for person, own in self.persons(labels).items():
            active = self.active.get(person)
            result += [active] if active in own else own
        return result

    def counts(self, label: str) -> bool:
        active = self.active.get(self.m.presence.person(label) or label)
        return active is None or active == label
