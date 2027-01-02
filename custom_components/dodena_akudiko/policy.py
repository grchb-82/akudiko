"""Pure, fail-closed policy used by voice and touch."""

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass

from .const import BLOCKED_PLATFORMS, INDIRECT_PLATFORMS, READ_DOMAINS, SECURED_COVERS, WRITE_DOMAINS

ENTITY_PATTERN = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+\Z")
MOST_IN_AREA = 2          # AKUDIKOs in one area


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
    # Areas of all members of a group or scene; None stands for a member without a clear area.
    member_areas: frozenset[str | None] = frozenset()
    device_class: str | None = None
    # A scene that also moves a lock, a gate or something else that is never controlled by voice
    secured: bool = False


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


def roommates(options: Mapping, device_id: str | None) -> list[str]:
    """The other AKUDIKOs in the area of a device."""
    pods = options.get("pods", {})
    area = pods.get(device_id, {}).get("area")
    return [pod for pod, config in pods.items() if area and pod != device_id and config.get("area") == area]


def origin_area(options: Mapping, device_id: str | None) -> str:
    """A missing, ambiguous or unclassified origin receives no permissions."""
    pods = options.get("pods", {})
    if not device_id or device_id not in pods:
        raise Denied("unknown AKUDIKO")
    area = pods[device_id].get("area")
    shared, private = set(options.get("shared_areas", [])), set(options.get("private_areas", []))
    if not area or area not in shared | private or area in shared & private:
        raise Denied("unclassified origin")
    if len(roommates(options, device_id)) >= MOST_IN_AREA:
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


def without_room(options: Mapping, target: Target) -> bool:
    """A helper, list or scene without a room, which the administrator has released by name for the whole house."""
    return (not target.area and not target.device_area and not target.device_id
            and target.entity_id in options.get("allowed_entities", []))


def authorize_scene(options: Mapping, target: Target, open_areas: set[str]) -> None:
    """A scene acts on other entities, so it has to be named, and it must not reach into closed rooms."""
    if target.entity_id not in options.get("allowed_entities", []):
        raise Denied("individual release required")
    if target.secured:
        raise Denied("secured scene")
    if not target.member_areas - {None} <= open_areas:
        raise Denied("scene reaches other rooms")


def authorize(options: Mapping, device_id: str | None, target: Target, *, write: bool,
              local_only: bool = False, temporary_areas: frozenset[str] = frozenset(),
              own_areas: frozenset[str] = frozenset(), switchable: frozenset[str] = frozenset()) -> None:
    """Reading needs less than changing: a helper is readable with its type as soon as it has a room.

    "switchable" are private quarters that a spoken code has opened for commands. They stay closed for reading.
    """
    origin = origin_area(options, device_id)
    shared, private = set(options.get("shared_areas", [])), set(options.get("private_areas", []))
    open_areas = (shared | {origin} | temporary_areas | (switchable if write else frozenset())) - (shared & private)
    if not valid_entity_id(target.entity_id) or target.entity_id.split(".")[0] != target.domain:
        raise Denied("invalid target")
    if not entity_enabled(options, target.entity_id, target.domain):
        raise Denied("target not approved")
    if target.domain not in (WRITE_DOMAINS if write else READ_DOMAINS):
        raise Denied("unsupported domain")
    if not target.available:
        raise Denied("unavailable")
    if write and target.domain == "cover" and target.device_class in SECURED_COVERS:
        raise Denied("secured device")
    if target.domain == "scene":
        authorize_scene(options, target, open_areas)
    elif target.grouped:
        # A group acts on other entities. The administrator has to name it, and
        # it must not reach into a room that is closed to this pod.
        if target.domain not in {"light", "media_player"} or target.config_entity:
            raise Denied("not a direct entity")
        if target.domain == "light" and target.entity_id not in options.get("allowed_entities", []):
            raise Denied("group release required")
        if not target.member_areas or not target.member_areas <= ({origin} if local_only else open_areas):
            raise Denied("group reaches other rooms")
    elif target.config_entity or target.platform in BLOCKED_PLATFORMS:
        raise Denied("not a direct entity")
    if (write and needs_individual_release(target.platform, target.device_id, target.domain)
            and target.entity_id not in options.get("allowed_entities", [])):
        raise Denied("individual release required")
    # Conflicting assignments are ambiguous; never let an entity override
    # a private device's area by assigning itself to a shared area.
    if target.area and target.device_area and target.area != target.device_area:
        raise Denied("conflicting area assignment")
    if without_room(options, target):
        if local_only:
            raise Denied("touch is local only")
        return
    area = target.area or target.device_area
    if not area or area in shared & private or area not in shared | private:
        raise Denied("unclassified target")
    if local_only and area != origin:
        raise Denied("touch is local only")
    if area in private and area != origin:
        released = (area in temporary_areas and target.entity_id in options.get("allowed_entities", [])
                    or write and area in switchable)
        if local_only or not released and (write or area not in own_areas):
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


def setpoint_limits(attributes: Mapping) -> tuple[float, float]:
    """Common range of the thermostat and of the house, 5 to 30 °C."""
    limits = []
    for key, bound, choose in (("min_temp", 5.0, max), ("max_temp", 30.0, min)):
        value = attributes.get(key)
        limits.append(bound if value is None else choose(bound, finite_number(value)))
    if not limits[0] < limits[1]:
        raise Denied("invalid thermostat range")
    return limits[0], limits[1]


def setpoint_step(attributes: Mapping) -> float:
    """Increment of the thermostat; half a degree if it states none."""
    step = attributes.get("target_temp_step")
    if isinstance(step, bool) or not isinstance(step, (int, float)) or not math.isfinite(step) or step <= 0:
        return 0.5
    return float(step)


def temperature(attributes: Mapping, mode: str, *, value: object = None,
                direction: int | None = None) -> float:
    """Celsius single-setpoint control, identical safety envelope to firmware."""
    if mode == "off":
        raise Denied("thermostat is off")
    if mode not in {"heat", "cool", "auto", "heat_cool"}:
        raise Denied("no single setpoint")
    lower, upper = setpoint_limits(attributes)
    step, current = setpoint_step(attributes), attributes.get("temperature")
    if current is None and (direction is not None or attributes.get("target_temp_low") is not None):
        raise Denied("no single setpoint")
    if direction is not None:
        if direction not in {-1, 1} or isinstance(direction, bool):
            raise Denied("invalid direction")
        current = finite_number(current)
        proposed = round(current + direction * step, 2)
        # From outside, e.g. frost protection at 4.5 °C, the nearest limit is reached first.
        if current < lower and direction > 0:
            proposed = max(lower, proposed)
        elif current > upper and direction < 0:
            proposed = min(upper, proposed)
    else:
        proposed = finite_number(value)
        # Thermostats count their increments from zero, from their minimum or from the present value.
        starts = [0.0, *(finite_number(start) for start in (attributes.get("min_temp"), current) if start is not None)]
        if all(abs((proposed - start) / step - round((proposed - start) / step)) > 0.001 for start in starts):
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
