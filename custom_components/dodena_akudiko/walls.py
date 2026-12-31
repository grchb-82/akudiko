"""Walls, doors and chimneys of the location display, and how much they weaken a beacon on its way.

Every entry is a line from x, y to x2, y2 on one deck. A chimney is the rectangle between these two corners.
A door is a gap in the wall it lies in. Tiles belong to the room: 1 for tiles up to the ceiling, 0.5 for half
of the height; they weaken every wall of that room a little more.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import math

from .building import MAIN, part_of, rectangles
from .policy import Denied, finite_number

ENDS = ("x", "y", "x2", "y2")
DOOR, CHIMNEY = "door", "chimney"
# Kind -> usual loss in dB. Rather a little too low: too much harms the location, too little hardly does.
KINDS = {"brick": 3.0, "drywall": 1.5, "concrete": 10.0, "window": 1.5, DOOR: 0.5, CHIMNEY: 4.0}
TILES_LOSS = 2.0             # dB for tiles up to the ceiling
WALL_LOSS_RANGE = (0.0, 30.0)
MAX_WALLS = 150
SHORTEST = 0.1               # metres
GAP = 0.3                    # metres; a door this close to a wall lies in it
BESIDE = 0.3                 # metres between a wall and the entered outline of its room
Point = tuple[float, float]


def tiles_entry(value: object) -> dict[str, float]:
    """Tiles of a room for the options; empty or 0 means none."""
    if value in (None, ""):
        return {}
    share = finite_number(value)
    if not 0 <= share <= 1:
        raise Denied("invalid tiles")
    return {"tiles": share} if share else {}


def wall_entry(kind: object, deck: int | None, ends: Iterable[object], loss: object) -> dict:
    """One wall for the options."""
    if kind not in KINDS or deck is None:
        raise Denied("invalid wall")
    x, y, x2, y2 = places = [finite_number(value) for value in ends]
    if any(abs(value) > 1000 for value in places) or math.dist((x, y), (x2, y2)) < SHORTEST:
        raise Denied("invalid wall")
    if kind == CHIMNEY and min(abs(x2 - x), abs(y2 - y)) < SHORTEST:
        raise Denied("invalid wall")
    entry = {"kind": kind, "deck": deck, **dict(zip(ENDS, places))}
    if loss not in (None, ""):
        own = finite_number(loss)
        if not WALL_LOSS_RANGE[0] <= own <= WALL_LOSS_RANGE[1]:
            raise Denied("invalid wall")
        entry["loss"] = own
    return entry


def loss_of(wall: Mapping) -> float:
    return wall.get("loss", KINDS[wall["kind"]])


def lost_doors(walls: Iterable[Mapping]) -> list[Mapping]:
    """Doors that lie in no wall and therefore change nothing."""
    walls = list(walls)
    solid = [wall for wall in walls if wall["kind"] not in (DOOR, CHIMNEY)]
    return [door for door in walls if door["kind"] == DOOR
            and not any(gap_in(wall, door) for wall in solid if (wall["deck"], part_of(wall)) == (door["deck"], part_of(door)))]


def gap_in(wall: Mapping, door: Mapping) -> tuple[float, float] | None:
    """Where a door begins and ends along a wall in metres, or None if it lies elsewhere."""
    length = math.dist((wall["x"], wall["y"]), (wall["x2"], wall["y2"]))
    along = (wall["x2"] - wall["x"]) / length, (wall["y2"] - wall["y"]) / length

    def place(x: float, y: float) -> tuple[float, float]:
        """Distance from the start along the wall, and from the wall."""
        x, y = x - wall["x"], y - wall["y"]
        return x * along[0] + y * along[1], x * along[1] - y * along[0]
    (one, beside), (other, too) = place(door["x"], door["y"]), place(door["x2"], door["y2"])
    first, last = max(0.0, min(one, other)), min(length, max(one, other))
    # A door across the wall belongs to another one.
    if max(abs(beside), abs(too)) > GAP or abs(other - one) <= abs(too - beside) or first >= last:
        return None
    return first, last


def walls_of(options: Mapping, part: str | None) -> list[Mapping]:
    """Walls of one part of the building."""
    return [wall for wall in options.get("walls", ()) if part_of(wall) == (part or MAIN)]


@dataclass(frozen=True)
class Piece:
    """Part of a wall with the same loss everywhere."""
    start: Point
    end: Point
    loss: float

    def crossed(self, one: Point, other: Point) -> bool:
        """Whether the way between two points leads through. A point on the wall itself counts for one side only."""
        # Asked very often, therefore without further functions.
        (ax, ay), (bx, by), (x, y), (x2, y2) = self.start, self.end, one, other
        across, along, way_x, way_y = bx - ax, by - ay, x2 - x, y2 - y
        if (across * (y - ay) - along * (x - ax) > 0) == (across * (y2 - ay) - along * (x2 - ax) > 0):
            return False
        return (way_x * (ay - y) - way_y * (ax - x) > 0) != (way_x * (by - y) - way_y * (bx - x) > 0)


@dataclass(frozen=True)
class Block:
    """A chimney; it counts once, however the way leads through."""
    left: float
    lower: float
    right: float
    upper: float
    loss: float

    def crossed(self, one: Point, other: Point) -> bool:
        return inside(one, other, self.left, self.lower, self.right, self.upper) is not None


def inside(one: Point, other: Point, left: float, lower: float, right: float, upper: float) -> tuple[float, float] | None:
    """Shares of a line between which it runs through a rectangle, or None."""
    first, last = 0.0, 1.0
    for start, end, low, high in ((one[0], other[0], left, right), (one[1], other[1], lower, upper)):
        way = end - start
        if abs(way) < 1e-9:
            if not low <= start <= high:
                return None
            continue
        entry, leave = sorted(((low - start) / way, (high - start) / way))
        first, last = max(first, entry), min(last, leave)
    return (first, last) if first < last else None


class Walls:
    """What stands in the way on every deck; made anew only after a change of the options."""

    def __init__(self, walls: Iterable[Mapping], rooms: Iterable[Mapping]):
        walls = list(walls)
        tiled = [(room["deck"], shape, room["tiles"]) for room in rooms if room.get("tiles") for shape in rectangles(room)]
        self.decks: dict[int, list[Piece | Block]] = {}
        for wall in walls:
            if wall["kind"] == DOOR:
                continue
            here = self.decks.setdefault(wall["deck"], [])
            if wall["kind"] == CHIMNEY:
                (left, right), (lower, upper) = sorted((wall["x"], wall["x2"])), sorted((wall["y"], wall["y2"]))
                here.append(Block(left, lower, right, upper, loss_of(wall)))
            else:
                doors = [door for door in walls if door["kind"] == DOOR and door["deck"] == wall["deck"]]
                here += self.pieces(wall, doors, [(shape, share) for deck, shape, share in tiled if deck == wall["deck"]])

    @staticmethod
    def pieces(wall: Mapping, doors: list[Mapping], tiled: list[tuple[Mapping, float]]) -> Iterable[Piece]:
        """The wall, divided where a door or a tiled room begins and ends."""
        start, end = (wall["x"], wall["y"]), (wall["x2"], wall["y2"])
        length = math.dist(start, end)
        along = (end[0] - start[0]) / length, (end[1] - start[1]) / length
        gaps = [(*gap, loss_of(door)) for door in doors if (gap := gap_in(wall, door))]
        covered = []
        for shape, share in tiled:
            if found := inside(start, end, shape["x"] - BESIDE, shape["y"] - BESIDE,
                               shape["x"] + shape["width"] + BESIDE, shape["y"] + shape["depth"] + BESIDE):
                covered.append((found[0] * length, found[1] * length, share * TILES_LOSS))
        borders = sorted({0.0, length} | {edge for first, last, _ in gaps + covered for edge in (first, last) if 0 < edge < length})
        for first, last in zip(borders, borders[1:]):
            middle = (first + last) / 2
            loss = min((loss for one, other, loss in gaps if one <= middle <= other), default=None)
            if loss is None:
                loss = loss_of(wall) + sum(more for one, other, more in covered if one <= middle <= other)
            yield Piece((start[0] + along[0] * first, start[1] + along[1] * first),
                        (start[0] + along[0] * last, start[1] + along[1] * last), loss)

    def loss(self, deck: int, one: Point, other: Point) -> float:
        """Loss of everything between two points on a deck."""
        return sum(obstacle.loss for obstacle in self.decks.get(deck, ()) if obstacle.crossed(one, other))
