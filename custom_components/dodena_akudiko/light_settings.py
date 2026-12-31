"""Brightness and color of lamps, limited to what a lamp can do."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from .policy import Denied

STEP, DARKEST = 20, 5           # percent; "dunkler" never switches a lamp off
# Names for the language model and in the sentences -> color, or color temperature in kelvin
COLORS: dict[str, tuple[int, int, int] | int] = {
    "rot": (255, 0, 0), "orange": (255, 120, 0), "gelb": (255, 210, 0), "grün": (0, 255, 0), "türkis": (0, 255, 170),
    "cyan": (0, 220, 255), "blau": (0, 0, 255), "lila": (150, 0, 255), "violett": (120, 0, 255), "magenta": (255, 0, 200),
    "pink": (255, 40, 140), "rosa": (255, 130, 180),
    "warmweiß": 2700, "weiß": 4000, "neutralweiß": 4000, "tageslicht": 5500, "kaltweiß": 6500,
}
COLDEST, WARMEST = 12000, 1000   # kelvin that somebody may name
NOT_DIMMABLE = {"onoff", "unknown"}
COLORFUL = {"hs", "xy", "rgb", "rgbw", "rgbww"}


@dataclass(frozen=True)
class LightSetting:
    brightness: int | None = None       # percent; 0 switches off
    change: int = 0                     # percentage points brighter or darker
    color: str | None = None            # key of COLORS
    kelvin: int | None = None           # color temperature as a number; it counts before a color

    @property
    def impossible(self) -> str:
        """Reason for a lamp that can only be switched."""
        return "no color" if self.color or self.kelvin else "not dimmable"

    def data(self, on: bool, attributes: Mapping) -> dict:
        """Values for the service light.turn_on, or the reason why this lamp stays as it is."""
        modes = set(attributes.get("supported_color_modes") or ())
        if not modes - NOT_DIMMABLE:
            raise Denied(self.impossible)
        result: dict[str, object] = {}
        if self.brightness is not None:
            if not 0 <= self.brightness <= 100:
                raise Denied("number outside limits")
            result["brightness_pct"] = self.brightness
        elif self.change:
            if not on:
                raise Denied("light is off")
            present = round((attributes.get("brightness") or 0) / 2.55)
            result["brightness_pct"] = max(DARKEST, min(100, present + self.change))
        if self.color is not None or self.kelvin is not None:
            if self.kelvin is not None and not WARMEST <= self.kelvin <= COLDEST:
                raise Denied("number outside limits")
            wanted = COLORS[self.color] if self.kelvin is None else self.kelvin
            if isinstance(wanted, tuple):
                if not modes & COLORFUL:
                    raise Denied("no color")
                result["rgb_color"] = wanted
            else:
                if not modes & (COLORFUL | {"color_temp"}):
                    raise Denied("no color")
                result["color_temp_kelvin"] = max(attributes.get("min_color_temp_kelvin") or 0,
                                                  min(wanted, attributes.get("max_color_temp_kelvin") or wanted))
        if not result:
            raise Denied("value missing")
        return result
