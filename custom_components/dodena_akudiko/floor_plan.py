"""Rooms and anchors of the location display as lists: for the options and for the action that fills them.

Both lists have the same columns everywhere. Nothing is taken over from a list with a mistake.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import area_registry as ar, device_registry as dr

from .const import DOMAIN
from .location import MAX_ROOMS, ROOM_CODE
from .policy import Denied, valid_coordinates, valid_deck, valid_rectangle

SHAPE, POSITION = ("x", "y", "width", "depth"), ("x", "y", "z")
PODS, ANCHORS, PI = "pods", "anchors", "pi_anchor"      # where the options keep an anchor
PI_NAME = "Raspberry Pi"
TOUCH = 0.06                                            # metres two rooms may overlap because of rounding


class PlanError(Exception):
    """A mistake in a list: key of the message, and the room or anchor it is about."""

    def __init__(self, key: str, where: str = ""):
        super().__init__(key)
        self.key, self.where = key, where


@dataclass(frozen=True)
class AnchorName:
    """A device that is set up as an anchor, and how it is called in the list."""
    name: str
    section: str
    key: str
    area: str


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
    return [{"area": area, "deck": str(rooms[area]["deck"]), "code": rooms[area]["code"], **{key: rooms[area][key] for key in SHAPE}}
            for area in ordered]


def read_rooms(rows: Iterable[Mapping], names: Mapping[str, str]) -> dict[str, dict]:
    """Rooms of a list; an area is named by its ID or its name."""
    known = {name.casefold(): area for area, name in names.items()} | {area: area for area in names}
    result: dict[str, dict] = {}
    for row in rows:
        spoken = str(row.get("area") or "").strip()
        area = known.get(spoken) or known.get(spoken.casefold())
        if area is None:
            raise PlanError("plan_area", spoken or "?")
        if area in result:
            raise PlanError("plan_twice", names[area])
        code = str(row.get("code") or names[area][:8]).strip().upper()
        if not ROOM_CODE.fullmatch(code):
            raise PlanError("plan_code", names[area])
        try:
            deck = valid_deck(row.get("deck"))
            shape = valid_rectangle(*(number(row.get(key)) for key in SHAPE))
        except Denied as err:
            raise PlanError("plan_outline", names[area]) from err
        if deck is None:
            raise PlanError("plan_outline", names[area])
        result[area] = {"deck": deck, "code": code, **shape}
    return result


def limited(rooms: dict[str, dict]) -> dict[str, dict]:
    if len(rooms) > MAX_ROOMS:
        raise PlanError("room_limit")
    return rooms


# Anchors

def anchor_names(hass: HomeAssistant, options: Mapping) -> list[AnchorName]:
    """All anchors that are set up, in the order of the list."""
    areas, devices, found = area_names(hass), dr.async_get(hass), []
    for key, config in options.get(PODS, {}).items():
        found.append((f"AKUDIKO {areas.get(config.get('area'), '?')}", PODS, key, config))
    for key, config in options.get(ANCHORS, {}).items():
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
        rows.append(row | dict(zip(POSITION, config.get("coordinates") or ())))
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
    result, named, seen = deepcopy(dict(options)), called(anchors, names), set()
    for row in rows:
        spoken = str(row.get("anchor") or "").strip()
        if (anchor := named.get(spoken.casefold())) is None:
            raise PlanError("plan_anchor", spoken or "?")
        if anchor in seen:
            raise PlanError("plan_twice", anchor.name)
        seen.add(anchor)
        config, position = settings_of(result, anchor), [number(row.get(key)) for key in POSITION]
        given = [value not in (None, "") for value in position]
        if any(given) and not all(given):
            raise PlanError("plan_position", anchor.name)
        try:
            config.update(valid_coordinates(all(given), *position, number(row.get("rssi_offset", config.get("rssi_offset", 0.0)))))
            if row.get("deck") not in (None, ""):
                config["deck"] = valid_deck(row["deck"])
        except Denied as err:
            raise PlanError("plan_position", anchor.name) from err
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
    listed = list(rooms.items())
    for index, (area, room) in enumerate(listed):
        for second, other in listed[index + 1:]:
            if (room["deck"] == other["deck"] and common(room["x"], room["width"], other["x"], other["width"]) > TOUCH
                    and common(room["y"], room["depth"], other["y"], other["depth"]) > TOUCH):
                found.append(f"{names.get(area, area)} und {names.get(second, second)} überschneiden sich.")
    for anchor in anchors:
        config, room = settings_of(options, anchor), rooms.get(anchor.area)
        if not (position := config.get("coordinates")) or not room:
            continue
        inside = all(room[start] - TOUCH <= value <= room[start] + room[size] + TOUCH
                     for value, start, size in ((position[0], "x", "width"), (position[1], "y", "depth")))
        if not inside or config.get("deck") not in (None, room["deck"]):
            found.append(f"{anchor.name} liegt außerhalb von {names.get(anchor.area, anchor.area)}.")
    return found


def fill(hass: HomeAssistant, entry: ConfigEntry, rooms: list[Mapping], anchors: list[Mapping]) -> dict:
    """Add or change the rooms and anchors of an action; everything that is not named stays as it is."""
    options, names = deepcopy(dict(entry.options)), area_names(hass)
    known = anchor_names(hass, options)
    try:
        options["rooms"] = limited(options.get("rooms", {}) | read_rooms(rooms, names))
        options = with_anchors(options, known, names, anchors, complete=False)
    except PlanError as err:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key=err.key,
                                     translation_placeholders={"where": err.where}) from err
    hass.config_entries.async_update_entry(entry, options=options)
    return {"rooms": len(rooms), "anchors": len(anchors), "hints": hints(options, known, names)}
