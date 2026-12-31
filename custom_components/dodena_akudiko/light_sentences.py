"""Fixed German sentences for brightness and color of the light that need no language model."""
import re

from .light_settings import COLDEST, COLORS, STEP, WARMEST, LightSetting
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
# "Licht an, 3000 Kelvin, 100 Prozent"; the speech recognition also writes "3.000 Kelvin".
KELVIN = re.compile(r"(?:\b(?:und|mit|auf|bei) )*(?P<kelvin>\b\d{1,2} ?\d{3}) kelvin\b")
SWITCHED_ON = re.compile(r"\b(?:an|ein|anmachen|anschalten|einschalten)\b")
BRIGHTNESS_BESIDE = re.compile(r"(?:\b(?:und|mit|auf|bei) )*\b(?P<percent>\d{1,3})(?: prozent)?$")
DIM = re.compile(rf"dimme? {LIGHT}(?: {IN} (?P<room>.+))?")


TOO = re.compile(r"(?:(?:es|hier|mir|uns|das|das licht) (?:ist|wird) |ist )?(?:(?:es|mir|hier) )*(?:etwas |ein bisschen |viel )?"
                 r"zu (?P<wrong>dunkel|hell)(?: hier)?")


def wrong_light(text: str) -> str | None:
    """"dunkel" or "hell" if somebody says that it is too much."""
    match = TOO.fullmatch(words(text))
    return match["wrong"] if match else None


def in_kelvin(sentence: str, match: re.Match) -> tuple[LightSetting, list[str]] | None:
    """Color temperature as a number, on its own or together with a brightness."""
    def tidy(rest: str) -> str:
        return " ".join(rest.split()).removesuffix(" und")

    rest = tidy(SWITCHED_ON.sub("", f"{sentence[:match.start()]} {sentence[match.end():]}"))
    if beside := BRIGHTNESS_BESIDE.search(rest):
        rest = tidy(rest[:beside.start()])
    if KELVIN.search(rest):
        return None
    # What is left names the light and the room, as in every other sentence about brightness.
    place = light_setting(f"{rest} heller")
    percent, kelvin = int(beside["percent"]) if beside else None, int(match["kelvin"].replace(" ", ""))
    if place is None or percent is not None and percent > 100 or not WARMEST <= kelvin <= COLDEST:
        return None
    return LightSetting(brightness=percent, kelvin=kelvin), place[1]


def light_setting(text: str) -> tuple[LightSetting, list[str]] | None:
    """Setting and possible names of the room, as in light_command."""
    sentence, rooms, setting = words(text), [], None
    if match := KELVIN.search(sentence):
        return in_kelvin(sentence, match)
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
