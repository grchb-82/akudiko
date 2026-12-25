"""Pure, fail-closed policy used by voice and touch."""

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass

from .const import BLOCKED_PLATFORMS, INDIRECT_PLATFORMS, READ_DOMAINS, WRITE_DOMAINS

ENTITY_PATTERN = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+\Z")


class Denied(ValueError):
    """The operation is not authorised or cannot safely be performed."""


@dataclass(frozen=True)
class Target:
    entity_id: str
    domain: str
    platform: str
    area: str | None
    device_area: str | None
    device_id: str | None
    available: bool
    grouped: bool
    config_entity: bool = False
    # Areas of all lights in a group; None stands for a light without a clear area.
    member_areas: frozenset[str | None] = frozenset()


def valid_entity_id(value: object) -> bool:
    return isinstance(value, str) and len(value) <= 255 and ENTITY_PATTERN.fullmatch(value) is not None


def finite_number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Denied("invalid number")
    try:
        number = float(value)
    except (ValueError, OverflowError) as err:
        raise Denied("invalid number") from err
    if not math.isfinite(number):
        raise Denied("invalid number")
    return number


def origin_area(options: Mapping, device_id: str | None) -> str:
    """A missing, ambiguous or unclassified origin receives no permissions."""
    pods = options.get("pods", {})
    if not device_id or device_id not in pods:
        raise Denied("unknown AKUDIKO")
    area = pods[device_id].get("area")
    shared, private = set(options.get("shared_areas", [])), set(options.get("private_areas", []))
    if not area or area not in shared | private or area in shared & private:
        raise Denied("unclassified origin")
    if sum(p.get("area") == area for p in pods.values()) != 1:
        raise Denied("ambiguous origin")
    return area


def entity_enabled(options: Mapping, entity_id: str, domain: str) -> bool:
    if entity_id in options.get("blocked_entities", []):
        return False
    return (entity_id in options.get("allowed_entities", []) or
            domain in options.get("automatic_domains", []))


def needs_individual_release(platform: str, device_id: str | None, domain: str | None = None) -> bool:
    """Helpers have no device that could confirm their room.

    A plug shown as a light stays with its device and counts as a normal lamp.
    """
    if platform == "switch_as_x" and domain == "light" and device_id:
        return False
    return not device_id or platform in INDIRECT_PLATFORMS


def authorize(options: Mapping, device_id: str | None, target: Target, *, write: bool,
              local_only: bool = False, temporary_areas: frozenset[str] = frozenset()) -> None:
    origin = origin_area(options, device_id)
    shared, private = set(options.get("shared_areas", [])), set(options.get("private_areas", []))
    if not valid_entity_id(target.entity_id) or target.entity_id.split(".")[0] != target.domain:
        raise Denied("invalid target")
    if not entity_enabled(options, target.entity_id, target.domain):
        raise Denied("target not approved")
    if target.domain not in (WRITE_DOMAINS if write else READ_DOMAINS):
        raise Denied("unsupported domain")
    if not target.available:
        raise Denied("unavailable")
    if target.grouped:
        # A group acts on other entities. The administrator has to name it, and
        # it must not reach into a room that is closed to this pod.
        if target.domain != "light" or target.config_entity:
            raise Denied("not a direct entity")
        if target.entity_id not in options.get("allowed_entities", []):
            raise Denied("group release required")
        open_areas = (shared | {origin} | temporary_areas) - (shared & private)
        if not target.member_areas or not target.member_areas <= ({origin} if local_only else open_areas):
            raise Denied("group reaches other rooms")
    elif target.config_entity or target.platform in BLOCKED_PLATFORMS:
        raise Denied("not a direct entity")
    if (needs_individual_release(target.platform, target.device_id, target.domain)
            and target.entity_id not in options.get("allowed_entities", [])):
        raise Denied("individual release required")
    # Conflicting assignments are ambiguous; never let an entity override
    # a private device's area by assigning itself to a shared area.
    if target.area and target.device_area and target.area != target.device_area:
        raise Denied("conflicting area assignment")
    area = target.area or target.device_area
    if not area or area in shared & private or area not in shared | private:
        raise Denied("unclassified target")
    if local_only and area != origin:
        raise Denied("touch is local only")
    if area in private and area != origin and (local_only or area not in temporary_areas or
            target.entity_id not in options.get("allowed_entities", [])):
        raise Denied("private quarters")


def hvac_mode(attributes: Mapping, on: bool, previous: str | None) -> str:
    """Mode for switching a thermostat; switching on returns to the previous mode."""
    modes = [mode for mode in attributes.get("hvac_modes") or () if isinstance(mode, str)]
    if "off" not in modes:
        raise Denied("thermostat cannot be switched")
    if not on:
        return "off"
    for mode in (previous, "heat", "auto", "heat_cool", *modes):
        if mode in modes and mode != "off":
            return mode
    raise Denied("thermostat cannot be switched")


def temperature(attributes: Mapping, mode: str, *, value: object = None,
                direction: int | None = None) -> float:
    """Celsius single-setpoint control, identical safety envelope to firmware."""
    if mode not in {"heat", "cool", "auto"}:
        raise Denied("thermostat has no active single setpoint")
    lower = max(5.0, finite_number(attributes.get("min_temp")))
    upper = min(30.0, finite_number(attributes.get("max_temp")))
    current = finite_number(attributes.get("temperature"))
    raw_step = attributes.get("target_temp_step", 0.5)
    step = finite_number(0.5 if raw_step is None else raw_step)
    if not lower < upper or not lower <= current <= upper or not 0 < step <= upper - lower:
        raise Denied("invalid thermostat range")
    if direction is not None:
        if direction not in {-1, 1} or isinstance(direction, bool):
            raise Denied("invalid direction")
        proposed = round(current + direction * step, 2)
    else:
        proposed = finite_number(value)
        # Align to the current setpoint's supported increments.
        if abs((proposed - current) / step - round((proposed - current) / step)) > 0.001:
            raise Denied("unsupported setpoint increment")
    if not lower <= proposed <= upper:
        raise Denied("setpoint outside limits")
    return proposed


def option(attributes: Mapping, value: object) -> str:
    """One of the options offered by a select entity."""
    if not isinstance(value, str) or value not in (attributes.get("options") or ()):
        raise Denied("unknown option")
    return value


def number(attributes: Mapping, value: object) -> float:
    """Value of a number entity within its limits and increments."""
    proposed = finite_number(value)
    lower, upper = finite_number(attributes.get("min")), finite_number(attributes.get("max"))
    if not lower <= proposed <= upper:
        raise Denied("number outside limits")
    step = attributes.get("step")
    if isinstance(step, (int, float)) and step > 0:
        steps = (proposed - lower) / step
        if abs(steps - round(steps)) > 0.001:
            raise Denied("unsupported increment")
    return proposed


def valid_coordinates(known: bool, x: object, y: object, z: object, offset: object) -> dict:
    offset_value = finite_number(offset)
    if not -30 <= offset_value <= 30:
        raise Denied("invalid calibration")
    if not known:
        return {"coordinates": None, "rssi_offset": offset_value}
    coords = [finite_number(v) for v in (x, y, z)]
    if any(abs(v) > 1000 for v in coords):
        raise Denied("coordinates out of range")
    return {"coordinates": coords, "rssi_offset": offset_value}


def valid_deck(value: object) -> int | None:
    """Floor of the house: -1 (basement) to 3 (attic); empty means unknown."""
    if value in (None, ""):
        return None
    if str(value) not in {"-1", "0", "1", "2", "3"}:
        raise Denied("invalid deck")
    return int(str(value))


def valid_rectangle(x: object, y: object, width: object, depth: object) -> dict:
    """Outline of a room in metres; x and y are its south-west corner."""
    values = [finite_number(v) for v in (x, y, width, depth)]
    if any(abs(v) > 1000 for v in values[:2]) or any(not 0.5 <= v <= 100 for v in values[2:]):
        raise Denied("invalid outline")
    return dict(zip(("x", "y", "width", "depth"), values))
