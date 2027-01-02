"""What covers, players and fans can be told, and the Home Assistant action for it."""
from __future__ import annotations

from collections.abc import Mapping

from .policy import Denied, finite_number, option

VOLUME_STEP = 10          # percentage points of "lauter" and "leiser"
PERCENT = "value"         # argument of the language model for a percentage
# Operation -> action and the feature of the device that it needs
SIMPLE = {
    "cover": {"open": ("open_cover", 1), "close": ("close_cover", 2), "stop": ("stop_cover", 8)},
    "fan": {"turn_on": ("turn_on", 32), "turn_off": ("turn_off", 16)},
    "media_player": {
        "turn_on": ("turn_on", 128), "turn_off": ("turn_off", 256), "play": ("media_play", 16384), "pause": ("media_pause", 1),
        "stop": ("media_stop", 4096), "next": ("media_next_track", 32), "previous": ("media_previous_track", 16)},
    "scene": {"turn_on": ("turn_on", 0)},
}
# Operation with a percentage -> action, its argument, feature, and what 100 percent are
WITH_PERCENT = {
    ("cover", "set_position"): ("set_cover_position", "position", 4, 100),
    ("fan", "set_speed"): ("set_percentage", "percentage", 1, 100),
    ("media_player", "set_volume"): ("volume_set", "volume_level", 4, 1.0),
}
VOLUME_SET, VOLUME_STEPS, SELECT_SOURCE = 4, 1024, 2048
OPERATIONS = sorted({operation for actions in SIMPLE.values() for operation in actions} - {"turn_on", "turn_off"}
                    | {operation for _, operation in WITH_PERCENT} | {"louder", "quieter"})


def action(domain: str, operation: str, value: object, attributes: Mapping) -> tuple[str, dict]:
    """Action and its arguments, or the reason why this device cannot do it."""
    features = int(attributes.get("supported_features") or 0)

    def need(feature: int) -> None:
        if feature and not features & feature:
            raise Denied("not offered")
    if (domain, operation) in WITH_PERCENT:
        name, argument, feature, full = WITH_PERCENT[domain, operation]
        need(feature)
        percent = finite_number(value)
        if not 0 <= percent <= 100:
            raise Denied("number outside limits")
        return name, {argument: round(percent / 100, 2) if full == 1.0 else round(percent)}
    if domain == "media_player" and operation in ("louder", "quieter"):
        points = VOLUME_STEP if value is None else finite_number(value)
        if not 0 < points <= 100:
            raise Denied("number outside limits")
        return louder(features, points if operation == "louder" else -points, attributes.get("volume_level"))
    if domain == "media_player" and operation == "select_option":
        need(SELECT_SOURCE)
        return "select_source", {"source": option({"options": attributes.get("source_list")}, value)}
    if (known := SIMPLE.get(domain, {}).get(operation)) is None or value is not None:
        raise Denied("unsupported operation")
    need(known[1])
    return known[0], {}


def louder(features: int, points: float, level: object) -> tuple[str, dict]:
    """Change by percentage points; a player that only knows steps goes one of its own."""
    if features & VOLUME_SET and isinstance(level, (int, float)) and not isinstance(level, bool):
        return "volume_set", {"volume_level": round(max(0.0, min(1.0, level + points / 100)), 2)}
    if features & (VOLUME_STEPS | VOLUME_SET):
        return "volume_up" if points > 0 else "volume_down", {}
    raise Denied("not offered")
