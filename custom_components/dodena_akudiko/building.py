"""Shapes of rooms, and the parts of a property: the main house, a garage or one wing of a house.

The options keep the first rectangle of a room as before, further ones in "more" and the part of the
building in "part". Both are missing if they are not needed.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping

from homeassistant.helpers import selector

MAIN = ""                               # part of everything without an entry; the only one the map shows
MAIN_NAMES = frozenset({"haupthaus", "haus", "main house"})
LONGEST_PART = 24
SHAPE = ("x", "y", "width", "depth")


# Rooms

def rectangles(room: Mapping) -> list[Mapping]:
    """All rectangles of a room."""
    return [room, *room.get("more", ())]


def largest(room: Mapping) -> Mapping:
    return max(rectangles(room), key=lambda shape: shape["width"] * shape["depth"])


def contains(room: Mapping, x: float, y: float, margin: float = 0.0) -> bool:
    return any(shape["x"] - margin <= x <= shape["x"] + shape["width"] + margin
               and shape["y"] - margin <= y <= shape["y"] + shape["depth"] + margin for shape in rectangles(room))


def outer_edges(shapes: Iterable[tuple[float, float, float, float]]) -> list[tuple[float, float, float, float]]:
    """Lines around rectangles (left, lower, right, upper) that belong together, without those between them."""
    shapes = list(shapes)
    xs = sorted({x for left, _, right, _ in shapes for x in (left, right)})
    ys = sorted({y for _, lower, _, upper in shapes for y in (lower, upper)})

    def inside(column: int, row: int) -> bool:
        return (0 <= column < len(xs) - 1 and 0 <= row < len(ys) - 1
                and any(left <= xs[column] and xs[column + 1] <= right and lower <= ys[row] and ys[row + 1] <= upper
                        for left, lower, right, upper in shapes))
    edges = [(xs[column], ys[row], xs[column], ys[row + 1]) for column in range(len(xs)) for row in range(len(ys) - 1)
             if inside(column - 1, row) != inside(column, row)]
    return edges + [(xs[column], ys[row], xs[column + 1], ys[row]) for row in range(len(ys)) for column in range(len(xs) - 1)
                    if inside(column, row - 1) != inside(column, row)]


# Parts of the building

def part_of(config: Mapping) -> str:
    return config.get("part") or MAIN


def coordinates_of(config: Mapping) -> list[float] | None:
    """For the exact position of the beacon alarm; parts of a building may be measured from different corners."""
    return config.get("coordinates") if part_of(config) == MAIN else None


def known_parts(options: Mapping) -> list[str]:
    """Names of all parts except the main house."""
    configs = [*options.get("rooms", {}).values(), *options.get("pods", {}).values(), *options.get("anchors", {}).values(),
               *options.get("walls", ()), options.get("pi_anchor") or {}]
    return sorted({part_of(config) for config in configs} - {MAIN}, key=str.casefold)


def part_entry(spoken: object, known: Iterable[str]) -> dict[str, str]:
    """Entry for the options, spelled like the parts that are there already; empty for the main house."""
    name = " ".join(str(spoken or "").split())[:LONGEST_PART].strip()
    if not name or name.casefold() in MAIN_NAMES:
        return {}
    return {"part": next((part for part in known if part.casefold() == name.casefold()), name)}


def part_selector(options: Mapping) -> selector.SelectSelector:
    """The known parts, or any new name."""
    return selector.SelectSelector(selector.SelectSelectorConfig(
        options=known_parts(options), custom_value=True, mode=selector.SelectSelectorMode.DROPDOWN))


def part_suggestion(existing: Mapping) -> dict[str, str]:
    return {"part": existing["part"]} if part_of(existing) else {}
