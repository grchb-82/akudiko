"""Rooms, walls and anchors of the location display as lists: for the options and for the action that fills them.

The lists have the same columns everywhere. Nothing is taken over from a list with a mistake.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import area_registry as ar, device_registry as dr

from .badges import badge_of
from .building import SHAPE, contains, known_parts, part_entry, part_of, part_suggestion, rectangles
from .const import DOMAIN
from .location import MAX_ROOMS, ROOM_CODE
from .policy import Denied, valid_coordinates, valid_deck, valid_rectangle
from .positioning import loss_entry
from .walls import ENDS, KINDS, MAX_WALLS, lost_doors, tiles_entry, wall_entry

POSITION = ("x", "y", "z")
PODS, ANCHORS, PI = "pods", "anchors", "pi_anchor"      # where the options keep an anchor
PI_NAME = "Raspberry Pi"
TOUCH = 0.06                                            # metres two rooms may overlap because of rounding


class PlanError(Exception):
    """A mistake in a list: key of the message, the room or anchor it is about, and the fields that are missing."""

    def __init__(self, key: str, where: str = "", missing: Iterable[str] = ()):
        super().__init__(key)
        self.key = key
        self.placeholders = {"where": where, "missing": ", ".join(missing)}


@dataclass(frozen=True)
class AnchorName:
    """A device that is set up as an anchor, and how it is called in the list."""
    name: str
    section: str
    key: str
    area: str


def column(row: Mapping, key: str) -> object:
    """The editor of Home Assistant reads an unquoted y as "yes", so the column arrives under another name."""
    return next((row[name] for name in ((key, True, "true") if key == "y" else (key,)) if name in row), None)


def given(row: Mapping, keys: Iterable[str]) -> list[str]:
    return [key for key in keys if column(row, key) not in (None, "")]


def number(value: object) -> object:
    """People write "4,2" as well as 4.2. Whatever is no number is refused later."""
    try:
        return float(value.replace(",", ".")) if isinstance(value, str) and value.strip() else value
    except ValueError:
        return value


def area_names(hass: HomeAssistant) -> dict[str, str]:
    return {area.id: area.name for area in ar.async_get(hass).async_list_areas()}


# Rooms

def room_rows(options: Mapping, names: Mapping[str, str]) -> list[dict]:
    rooms = options.get("rooms", {})
    ordered = sorted((area for area in rooms if area in names), key=lambda area: (rooms[area]["deck"], names[area].casefold()))
    return [{"area": area, "deck": str(rooms[area]["deck"]), "code": rooms[area]["code"], **{key: shape[key] for key in SHAPE},
             **loss_entry(rooms[area].get("floor_loss")), **tiles_entry(rooms[area].get("tiles")), **part_suggestion(rooms[area])}
            for area in ordered for shape in rectangles(rooms[area])]


def read_rooms(rows: Iterable[Mapping], names: Mapping[str, str], parts: Iterable[str]) -> dict[str, dict]:
    """Rooms of a list; an area is named by its ID or its name. Several rows of an area are one room."""
    known = {name.casefold(): area for area, name in names.items()} | {area: area for area in names}
    result, parts = {}, list(parts)
    for row in rows:
        spoken = str(row.get("area") or "").strip()
        area = known.get(spoken) or known.get(spoken.casefold())
        if area is None:
            raise PlanError("plan_area", spoken or "?")
        if missing := [key for key in ("deck", *SHAPE) if key not in given(row, ("deck", *SHAPE))]:
            raise PlanError("plan_missing", names[area], missing)
        code = str(row.get("code") or names[area][:8]).strip().upper()
        if not ROOM_CODE.fullmatch(code):
            raise PlanError("plan_code", names[area])
        try:
            deck = valid_deck(row.get("deck"))
            shape = valid_rectangle(*(number(column(row, key)) for key in SHAPE))
        except Denied as err:
            raise PlanError("plan_outline", names[area]) from err
        part = part_entry(row.get("part"), parts)
        parts += part.values()
        try:
            loss = loss_entry(number(row.get("floor_loss")))
        except Denied as err:
            raise PlanError("plan_loss", names[area]) from err
        try:
            tiles = tiles_entry(number(row.get("tiles")))
        except Denied as err:
            raise PlanError("plan_tiles", names[area]) from err
        if (room := result.get(area)) is None:
            result[area] = {"deck": deck, "code": code, **shape, **loss, **tiles, **part}
            continue
        if shape in [{key: known[key] for key in SHAPE} for known in rectangles(room)]:
            raise PlanError("plan_twice", names[area])
        if deck != room["deck"]:
            raise PlanError("plan_decks", names[area])
        room.setdefault("more", []).append(shape)
        result[area] = part | loss | tiles | room
    return result


def limited(rooms: dict[str, dict]) -> dict[str, dict]:
    if sum(len(rectangles(room)) for room in rooms.values()) > MAX_ROOMS:
        raise PlanError("room_limit")
    return rooms


# Walls

def wall_rows(options: Mapping) -> list[dict]:
    kinds = list(KINDS)
    ordered = sorted(options.get("walls", ()), key=lambda wall: (part_of(wall).casefold(), wall["deck"], kinds.index(wall["kind"])))
    return [{**wall, "deck": str(wall["deck"])} for wall in ordered]


def read_walls(rows: Iterable[Mapping], parts: Iterable[str]) -> list[dict]:
    """Walls, doors and chimneys of a list. They have no name, so a mistake is described by its row."""
    result, parts = [], list(parts)
    for line, row in enumerate(rows, 1):
        where = f"{line}"
        if missing := [key for key in ("kind", "deck", *ENDS) if key not in given(row, ("kind", "deck", *ENDS))]:
            raise PlanError("plan_wall_missing", where, missing)
        part = part_entry(row.get("part"), parts)
        parts += part.values()
        try:
            result.append(wall_entry(str(row["kind"]).strip().casefold(), valid_deck(row["deck"]),
                                     (number(column(row, key)) for key in ENDS), number(row.get("loss"))) | part)
        except Denied as err:
            raise PlanError("plan_wall", where) from err
    if len(result) > MAX_WALLS:
        raise PlanError("wall_limit")
    return result


# Anchors

def anchor_names(hass: HomeAssistant, options: Mapping) -> list[AnchorName]:
    """All anchors that are set up, in the order of the list."""
    areas, devices, found = area_names(hass), dr.async_get(hass), []
    for key, config in options.get(PODS, {}).items():
        found.append((f"AKUDIKO {areas.get(config.get('area'), '?')}", PODS, key, config))
    for key, config in options.get(ANCHORS, {}).items():
        if badge_of(config):
            continue           # somebody carries it
        device = devices.async_get(key)
        found.append(((device.name_by_user or device.name if device else None) or key[:8], ANCHORS, key, config))
    if config := options.get(PI):
        found.append((PI_NAME, PI, "", config))
    result, used = [], set()
    for name, section, key, config in sorted(found, key=lambda anchor: anchor[0].casefold()):
        unique, count = name, 2
        while unique.casefold() in used:
            unique, count = f"{name} {count}", count + 1
        used.add(unique.casefold())
        result.append(AnchorName(unique, section, key, config.get("area") or ""))
    return result


def settings_of(options: Mapping, anchor: AnchorName) -> dict:
    return options[anchor.section] if anchor.section == PI else options[anchor.section][anchor.key]


def anchor_rows(options: Mapping, anchors: list[AnchorName]) -> list[dict]:
    rows = []
    for anchor in anchors:
        config = settings_of(options, anchor)
        row = {"anchor": anchor.name, "rssi_offset": config.get("rssi_offset", 0.0)}
        if config.get("deck") is not None:
            row["deck"] = str(config["deck"])
        rows.append(row | dict(zip(POSITION, config.get("coordinates") or ())) | part_suggestion(config))
    return rows


def called(anchors: list[AnchorName], names: Mapping[str, str]) -> dict[str, AnchorName]:
    """Anchors by their name, and by their room if it is clear which one is meant: the AKUDIKO there, or the only device."""
    found = {anchor.name.casefold(): anchor for anchor in anchors}
    for area in {anchor.area for anchor in anchors} & set(names):
        there = [anchor for anchor in anchors if anchor.area == area]
        there = [anchor for anchor in there if anchor.section == PODS] or there
        if len(there) == 1:
            found.setdefault(names[area].casefold(), there[0])
    return found


def with_anchors(options: Mapping, anchors: list[AnchorName], names: Mapping[str, str], rows: Iterable[Mapping], *,
                 complete: bool) -> dict:
    """Options with the positions of a list. An anchor that is missing in a complete list loses its position."""
    result, named, seen, parts = deepcopy(dict(options)), called(anchors, names), set(), known_parts(options)
    for row in rows:
        spoken = str(row.get("anchor") or "").strip()
        if (anchor := named.get(spoken.casefold())) is None:
            raise PlanError("plan_anchor", spoken or "?")
        if anchor in seen:
            raise PlanError("plan_twice", anchor.name)
        seen.add(anchor)
        config, position = settings_of(result, anchor), [number(column(row, key)) for key in POSITION]
        measured = given(row, POSITION)
        if measured and len(measured) < len(POSITION):
            raise PlanError("plan_missing", anchor.name, [key for key in POSITION if key not in measured])
        try:
            config.update(valid_coordinates(bool(measured), *position, number(row.get("rssi_offset", config.get("rssi_offset", 0.0)))))
            if row.get("deck") not in (None, ""):
                config["deck"] = valid_deck(row["deck"])
        except Denied as err:
            raise PlanError("plan_position", anchor.name) from err
        if complete or "part" in row:
            config.pop("part", None)
            config.update(part_entry(row.get("part"), parts))
    if complete:
        for anchor in anchors:
            if anchor not in seen:
                settings_of(result, anchor)["coordinates"] = None
    return result


# What is possible, but probably a mistake

def hints(options: Mapping, anchors: list[AnchorName], names: Mapping[str, str]) -> list[str]:
    rooms, found = options.get("rooms", {}), []

    def common(one: float, size: float, other: float, other_size: float) -> float:
        return min(one + size, other + other_size) - max(one, other)

    def overlap(one: Mapping, other: Mapping, least: float = TOUCH) -> bool:
        return (common(one["x"], one["width"], other["x"], other["width"]) > least
                and common(one["y"], one["depth"], other["y"], other["depth"]) > least)
    listed = list(rooms.items())
    for index, (area, room) in enumerate(listed):
        for second, other in listed[index + 1:]:
            if (room["deck"] == other["deck"] and part_of(room) == part_of(other)
                    and any(overlap(one, two) for one in rectangles(room) for two in rectangles(other))):
                found.append(f"{names.get(area, area)} und {names.get(second, second)} überschneiden sich.")
        shapes = rectangles(room)
        if any(not any(overlap(one, two, -TOUCH) for two in shapes if two is not one) for one in shapes[1:]):
            found.append(f"Die Flächen von {names.get(area, area)} berühren sich nicht.")
    for door in lost_doors(options.get("walls", ())):
        found.append(f"Die Tür bei {door['x']:g} / {door['y']:g} auf Deck {door['deck']} liegt in keiner Wand.")
    for anchor in anchors:
        config, room = settings_of(options, anchor), rooms.get(anchor.area)
        if not (position := config.get("coordinates")) or not room:
            continue
        if part_of(config) != part_of(room):
            found.append(f"{anchor.name} und {names.get(anchor.area, anchor.area)} haben verschiedene Gebäudeteile.")
        elif not contains(room, *position[:2], TOUCH) or config.get("deck") not in (None, room["deck"]):
            found.append(f"{anchor.name} liegt außerhalb von {names.get(anchor.area, anchor.area)}.")
    return found


def fill(hass: HomeAssistant, entry: ConfigEntry, rooms: list[Mapping], anchors: list[Mapping], loss: float | None = None,
         walls: list[Mapping] | None = None) -> dict:
    """Add or change the rooms and anchors of an action; everything that is not named stays as it is.

    Walls have no name. A list of them therefore replaces all that were entered before.
    """
    options, names = deepcopy(dict(entry.options)), area_names(hass)
    known = anchor_names(hass, options)
    try:
        options["rooms"] = limited(options.get("rooms", {}) | read_rooms(rooms, names, known_parts(options)))
        if walls is not None:
            options["walls"] = read_walls(walls, known_parts(options))
        options = with_anchors(options, known, names, anchors, complete=False) | loss_entry(loss)
    except PlanError as err:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key=err.key,
                                     translation_placeholders=err.placeholders) from err
    hass.config_entries.async_update_entry(entry, options=options)
    return {"rooms": len(rooms), "walls": len(walls or ()), "anchors": len(anchors), "hints": hints(options, known, names)}
