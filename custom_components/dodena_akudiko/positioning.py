"""Deck, room and position of a beacon from the levels at all anchors that receive it.

Every possible place in the entered rooms, and around anchors in other rooms, is compared with the measured
levels: how strong would the beacon be at each anchor from there? Distance in all three dimensions and the
ceilings and walls in between count. The places that fit best give the deck and the room. A person in the way weakens
all levels alike; this is allowed for.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import math

from .building import contains, rectangles
from .policy import Denied, finite_number
from .walls import Walls

FLOOR_LOSS = 8.0             # dB of a ceiling with wooden beams; can be changed in the options
FLOOR_LOSS_RANGE = (0.0, 30.0)
DECK_HEIGHT = 3.0            # metres, for a deck without anchors
STEP, MOST_PLACES = 0.5, 1500      # metres between two places; fewer of them in large buildings
AROUND = 4.0                 # metres; width of the field around an anchor whose room is not entered
NEAREST = 0.5                # metres; closer to an anchor the level says nothing more
THROUGH_FLOORS = 0.5         # part of the loss of walls that counts on the way to another deck; the signal also finds other ways
SPREAD, SPREAD_BY_FLOOR = 5.0, 4.0     # dB a level usually differs; more with every ceiling in between
SHIFT, SHIFT_UNKNOWN = 4.0, 12.0       # dB all levels may differ together; more without a calibration
EXPONENTS = (2.5, 3.0)       # walls and furniture may weaken the levels more than the entered exponent says
STRONGEST = 3.0              # without a calibration the deck of the strongest anchor is this many times as probable
STAY = 3.0                   # another deck must be this many times as probable before it is shown
SURE = 0.5                   # probability from which a room is named without a doubt


@dataclass(frozen=True)
class Station:
    """Place of an anchor."""
    id: str
    deck: int
    x: float
    y: float
    z: float
    area: str | None = None


@dataclass(frozen=True)
class Spot:
    deck: int
    x: float
    y: float
    error: float
    area: str | None
    sure: bool


@dataclass(frozen=True)
class Cell:
    x: float
    y: float
    area: str | None


def floor_loss(options: Mapping) -> float:
    return options.get("floor_loss", FLOOR_LOSS)


def loss_entry(value: object) -> dict[str, float]:
    """Loss of a ceiling for the options; empty means the usual one."""
    if value in (None, ""):
        return {}
    loss = finite_number(value)
    if not FLOOR_LOSS_RANGE[0] <= loss <= FLOOR_LOSS_RANGE[1]:
        raise Denied("invalid floor loss")
    return {"floor_loss": loss}


def heights(stations: Iterable[Station], decks: Iterable[int]) -> dict[int, float]:
    """Height of a beacon on every deck: like the anchors there, otherwise counted from the closest deck with anchors."""
    known: dict[int, list[float]] = {}
    for station in stations:
        known.setdefault(station.deck, []).append(station.z)
    middle = {deck: sorted(values)[len(values) // 2] for deck, values in known.items()}
    closest = {deck: min(middle, key=lambda other: abs(other - deck)) for deck in decks}
    return {deck: middle[near] + (deck - near) * DECK_HEIGHT for deck, near in closest.items()}


class Building:
    """What the plan says about all places of one part of a building; made anew only after a change of the options."""

    def __init__(self, stations: list[Station], rooms: Mapping[str, Mapping], loss: float, walls: Iterable[Mapping] = ()):
        self.walls, rooms = Walls(walls, rooms.values()), dict(rooms)
        for station in stations:
            if station.area not in rooms:
                rooms[station.area] = {"deck": station.deck, "x": station.x - AROUND / 2, "y": station.y - AROUND / 2,
                                       "width": AROUND, "depth": AROUND}
        self.stations, self.rooms, self.loss = stations, rooms, loss
        self.decks = sorted({room["deck"] for room in rooms.values()})
        self.height = heights(stations, self.decks)
        shapes = {deck: [(area, shape) for area, room in rooms.items() if room["deck"] == deck for shape in rectangles(room)]
                  for deck in self.decks}
        size = sum(shape["width"] * shape["depth"] for found in shapes.values() for _, shape in found)
        step = max(STEP, math.sqrt(size / MOST_PLACES))
        self.cells = {deck: [cell for area, shape in found for cell in self.split(area, shape, step)] for deck, found in shapes.items()}
        # Room whose floor is weaker or stronger than the others -> its own value
        self.special = [(room, room["floor_loss"]) for room in rooms.values() if room.get("floor_loss") is not None]
        self.paths = {station.id: {deck: [self.path(station, deck, cell) for cell in cells] for deck, cells in self.cells.items()}
                      for station in stations}

    @staticmethod
    def split(area: str | None, shape: Mapping, step: float) -> list[Cell]:
        """Places in the middle of equal fields; even the smallest room gets one."""
        columns, rows = max(1, round(shape["width"] / step)), max(1, round(shape["depth"] / step))
        return [Cell(shape["x"] + (column + 0.5) * shape["width"] / columns, shape["y"] + (row + 0.5) * shape["depth"] / rows, area)
                for column in range(columns) for row in range(rows)]

    def path(self, station: Station, deck: int, cell: Cell) -> tuple[float, float]:
        """Loss by the distance, to be multiplied by the exponent, and by the ceilings and walls."""
        rise = self.height[deck] - station.z
        way = math.dist((cell.x, cell.y, rise), (station.x, station.y, 0.0))
        ceilings = sum(self.ceiling(level, station, deck, cell)
                       for level in range(min(deck, station.deck) + 1, max(deck, station.deck) + 1))
        return 10 * math.log10(max(way, NEAREST)), ceilings + self.obstacles(station, deck, cell)

    def obstacles(self, station: Station, deck: int, cell: Cell) -> float:
        """Loss in the walls of all decks on the way."""
        def place(share: float) -> tuple[float, float]:
            share = max(0.0, min(1.0, share))
            return station.x + share * (cell.x - station.x), station.y + share * (cell.y - station.y)
        if deck == station.deck:
            return self.walls.loss(deck, place(0), place(1))
        # Every deck has its part of the way, from the middle between two decks to the next one.
        span = deck - station.deck
        return THROUGH_FLOORS * sum(self.walls.loss(level, place((level - station.deck) / span - 0.5 / abs(span)),
                                                    place((level - station.deck) / span + 0.5 / abs(span)))
                                    for level in self.walls.decks if min(deck, station.deck) <= level <= max(deck, station.deck))

    def ceiling(self, level: int, station: Station, deck: int, cell: Cell) -> float:
        """Loss in the floor of a deck, where the way crosses it."""
        if self.special:
            # The floors lie evenly between both ends.
            share = (level - 0.5 - station.deck) / (deck - station.deck)
            x, y = station.x + share * (cell.x - station.x), station.y + share * (cell.y - station.y)
            for room, loss in self.special:
                if room["deck"] == level and contains(room, x, y):
                    return loss
        return self.loss

    def moving_paths(self, station: Station, deck: int) -> list[tuple[float, float]]:
        """The same for an anchor that somebody carries; walls are left out, because its place changes all the time."""
        rise, ceilings = self.height[deck] - station.z, self.loss * abs(deck - station.deck)
        return [(10 * math.log10(max(math.dist((cell.x, cell.y, rise), (station.x, station.y, 0.0)), NEAREST)), ceilings)
                for cell in self.cells[deck]]

    def find(self, levels: Mapping[str, float], reference: float, exponent: float, calibrated: bool, last: int | None,
             moving: tuple[tuple[Station, float, float], ...] = ()) -> Spot | None:
        """The most probable place for these levels; "last" is the deck shown before.

        "moving" are anchors that persons carry, each with its level and its weight compared with the others.
        """
        heard = [(station, levels[station.id]) for station in self.stations if station.id in levels]
        if not heard or len(heard) + len(moving) < 2:
            return None
        shift = 1 / (SHIFT if calibrated else SHIFT_UNKNOWN) ** 2
        strongest = max(heard, key=lambda pair: pair[1])[0].deck
        steeper = [max(0.0, other - exponent) for other in EXPONENTS]
        misfits: dict[int, list[tuple[float, ...]]] = {}
        for deck, cells in self.cells.items():
            rows, total = [], shift
            constant = 0.0 if calibrated or deck == strongest else 2 * math.log(STRONGEST)
            for station, level in heard:
                spread = SPREAD ** 2 + (SPREAD_BY_FLOOR * (deck - station.deck)) ** 2
                rows.append((self.paths[station.id][deck], level - reference, 1 / spread))
                total += 1 / spread
                constant += math.log(spread)
            for station, level, share in moving:
                spread = SPREAD ** 2 + (SPREAD_BY_FLOOR * (deck - station.deck)) ** 2
                rows.append((self.moving_paths(station, deck), level - reference, share / spread))
                total += share / spread
                constant += share * math.log(spread)
            constant += math.log(total)
            found = []
            for index in range(len(cells)):
                first = second = way = way_miss = way_way = 0.0
                for paths, level, weight in rows:
                    far, ceilings = paths[index]
                    miss = level + exponent * far + ceilings
                    first += weight * miss
                    second += weight * miss * miss
                    way += weight * far
                    way_miss += weight * far * miss
                    way_way += weight * far * far
                # The same sums also give the misfit for a larger exponent.
                found.append(tuple(second + more * (2 * way_miss + more * way_way) - (first + more * way) ** 2 / total + constant
                                   for more in (0.0, *steeper)))
            misfits[deck] = found
        best = min(min(misfit) for found in misfits.values() for misfit in found)
        chances = {deck: [sum(math.exp((best - one) / 2) for one in misfit) for misfit in found] for deck, found in misfits.items()}
        whole = {deck: sum(found) for deck, found in chances.items()}
        deck = max(whole, key=whole.get)
        if last in whole and whole[last] * STAY >= whole[deck]:
            deck = last
        return self.spot(deck, chances[deck], sum(whole.values()))

    def spot(self, deck: int, chances: list[float], total: float) -> Spot:
        cells, shares = self.cells[deck], {}
        for cell, chance in zip(cells, chances):
            shares[cell.area] = shares.get(cell.area, 0.0) + chance
        area = max(shares, key=shares.get)

        def middle(within) -> tuple[float, float]:
            used = [(cell, chance) for cell, chance in zip(cells, chances) if cell.area in within]
            weight = sum(chance for _, chance in used)
            return sum(chance * cell.x for cell, chance in used) / weight, sum(chance * cell.y for cell, chance in used) / weight
        x, y = middle(shares)
        if not contains(self.rooms[area], x, y):
            x, y = middle({area})
            if not contains(self.rooms[area], x, y):       # a room around a corner
                cell = max(((cell, chance) for cell, chance in zip(cells, chances) if cell.area == area), key=lambda pair: pair[1])[0]
                x, y = cell.x, cell.y
        error = math.sqrt(sum(chance * ((cell.x - x) ** 2 + (cell.y - y) ** 2) for cell, chance in zip(cells, chances)) / sum(chances))
        return Spot(deck, x, y, error, area, shares[area] / total >= SURE)
