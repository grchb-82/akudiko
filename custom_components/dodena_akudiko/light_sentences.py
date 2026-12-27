"""Fixed German sentences for brightness and color of the light that need no language model."""
import re

from .light_settings import COLORS, STEP, LightSetting
from .sentences import IN, LIGHT, words

NAMES = {name.casefold(): name for name in COLORS} | {"warm weiss": "warmweiß", "kalt weiss": "kaltweiß", "warm": "warmweiß",
                                                      "kalt": "kaltweiß"}
VERB = r"(?:(?:mache?|schalte?|stelle?|setze?|dimme?|färbe?|regele?|regle) )?"
END = r"(?: (?:machen|schalten|stellen|einstellen|dimmen|setzen))?"
PERCENT = r"(?:auf )?(?P<percent>\d{1,3}) prozent|auf (?P<number>\d{1,3})"
CHANGE = r"(?:(?:etwas|ein bisschen|ein wenig|noch) )*(?P<change>heller|dunkler)"
COLOR = rf"(?:auf |in )?(?P<color>{'|'.join(sorted(map(re.escape, NAMES), key=len, reverse=True))})"
VALUE = rf"(?:{PERCENT}|{CHANGE}|{COLOR}){END}"
BRIGHTNESS = r"(?:(?:die|der) )?helligkeit(?: (?:vom|des|der) (?:licht|lichts|lampen))?"
SENTENCES = tuple(re.compile(pattern) for pattern in (
    rf"{VERB}(?:{LIGHT}|{BRIGHTNESS})(?: {IN} (?P<room>.+?))? {VALUE}",      # Licht (in der Küche) auf 50 Prozent
    rf"{VERB}{LIGHT} {VALUE} {IN} (?P<room>.+)",                             # Licht heller in der Küche
    rf"{VERB}{IN} (?P<room>.+?) {LIGHT} {VALUE}",                            # in der Küche das Licht rot
    rf"{VERB}(?:das )?(?P<room>\S+?) ?licht {VALUE}",                        # Küchenlicht auf 30 Prozent
    rf"(?:mache? )?(?:es )?{CHANGE}",                                        # mach es heller
))
DIM = re.compile(rf"dimme? {LIGHT}(?: {IN} (?P<room>.+))?")


TOO = re.compile(r"(?:(?:es|hier|mir|uns|das|das licht) (?:ist|wird) |ist )?(?:(?:es|mir|hier) )*(?:etwas |ein bisschen |viel )?"
                 r"zu (?P<wrong>dunkel|hell)(?: hier)?")


def wrong_light(text: str) -> str | None:
    """"dunkel" or "hell" if somebody says that it is too much."""
    match = TOO.fullmatch(words(text))
    return match["wrong"] if match else None


def light_setting(text: str) -> tuple[LightSetting, list[str]] | None:
    """Setting and possible names of the room, as in light_command."""
    sentence, rooms, setting = words(text), [], None
    if match := DIM.fullmatch(sentence):
        if match["room"] is None:
            return LightSetting(change=-STEP), []
    for pattern in SENTENCES:
        if found := pattern.fullmatch(sentence):
            parts = found.groupdict()
            if percent := parts.get("percent") or parts.get("number"):
                if int(percent) > 100:
                    return None
                wanted = LightSetting(brightness=int(percent))
            elif parts.get("change"):
                wanted = LightSetting(change=STEP if parts["change"] == "heller" else -STEP)
            else:
                wanted = LightSetting(color=NAMES[parts["color"]])
            if (room := parts.get("room")) is None:
                return wanted, []
            setting = setting or wanted
            rooms += [room, room.removesuffix("n")]
    if setting is None and match and match["room"]:
        return LightSetting(change=-STEP), [match["room"]]
    return (setting, list(dict.fromkeys(rooms))) if setting else None
