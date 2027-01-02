"""Badges that persons carry as moving anchors: an option for every further anchor, see the README.

A badge measures the other beacons like an anchor at a fixed place. It counts only if the fixed anchors alone give its
own position precisely enough at the moment of the measurement, and then with half the weight of a fixed anchor. Other
badges never take part in finding a badge, so that no two of them can confirm each other.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from .policy import Denied, finite_number

WEIGHT = 0.5                  # compared with a fixed anchor, at a precision of one metre or better
PRECISION = 1.0               # metres; how exactly a badge has to be located
PRECISION_RANGE = (1.0, 3.0)


@dataclass(frozen=True)
class Spotted:
    """Place of a badge when it measured."""
    at: float
    part: str
    deck: int
    x: float
    y: float
    z: float
    error: float
    shown: bool = False        # whether others may see where this badge is

    @property
    def weight(self) -> float:
        """Beyond one metre the weight falls with the square of the error."""
        return WEIGHT / max(1.0, self.error) ** 2


def badge_of(config: Mapping) -> str | None:
    """Beacon that an anchor carries with it, or None for an anchor at a fixed place."""
    return config.get("badge")


def badge_entry(beacon: str | None, precision: object, beacons: Mapping) -> dict:
    """Options of an anchor; empty for a fixed place."""
    if not beacon:
        return {}
    limit = finite_number(PRECISION if precision in (None, "") else precision)
    if beacon not in beacons or not PRECISION_RANGE[0] <= limit <= PRECISION_RANGE[1]:
        raise Denied("badge")
    return {"badge": beacon, "badge_precision": limit, "coordinates": None, "deck": None}


class Badges:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.spotted: dict[tuple[str, str], Spotted] = {}       # (badge, measured beacon) -> place at that moment

    def clear(self) -> None:
        self.spotted.clear()

    def measured(self, anchor: str, config: Mapping, beacons: list[str]) -> None:
        """A badge has measured beacons: remember where it was."""
        place = self.place(config)
        for beacon in beacons:
            if place is None or beacon == badge_of(config):
                self.spotted.pop((anchor, beacon), None)
            else:
                self.spotted[anchor, beacon] = place

    def place(self, config: Mapping) -> Spotted | None:
        """Own place of a badge from the fixed anchors, if it is precise enough."""
        label = badge_of(config)
        beacon = self.c.options.get("beacons", {}).get(label, {})
        if not beacon.get("consent") or not beacon.get("calibrated"):
            return None
        found = self.m.location.fixed_spot(label)
        if found is None:
            return None
        part, spot, height = found
        if not spot.sure or spot.error > config.get("badge_precision", PRECISION):
            return None
        return Spotted(self.m.anchors.clock(), part, spot.deck, spot.x, spot.y, height, spot.error, bool(beacon.get("show_location")))

    def near(self, beacon: str, part: str) -> list[tuple[str, Spotted, float]]:
        """Badges that measure a beacon, each with its place and the level."""
        result = []
        for sample in self.m.anchors.fresh(beacon):
            config = self.c.options.get("anchors", {}).get(sample.anchor, {})
            place = self.spotted.get((sample.anchor, beacon))
            # The place and the level belong to the same measurement.
            if badge_of(config) and place and place.part == part and abs(place.at - sample.received) <= 1:
                result.append((sample.anchor, place, sample.rssi + sample.offset))
        return sorted(result, key=lambda entry: entry[0])
