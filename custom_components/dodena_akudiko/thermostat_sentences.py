"""Fixed German sentences for the thermostat of a room that need no language model."""
import re

from .sentences import IN, words

POLITE = re.compile(r"^(?:(?:kannst|könntest|würdest|kannste) (?:du )?)(?:mir )?")
# Words without a meaning for the command
FILLERS = {"auch", "einmal", "ganz", "komplett", "nun", "und", "wieder"}
HEATING = r"(?:thermostate?|heizung(?:en)?|heizkörper|heizungsthermostate?)"
# Heizung, Heizung (im) Schlafzimmer, im Schlafzimmer die Heizung, Schlafzimmerheizung
DEVICES = tuple(rf"(?:(?:das|die|den|der|meine?) )?{name}" for name in (
    HEATING, rf"{HEATING} (?:{IN} )?(?P<room>.+?)", rf"(?P<room>[\w-]+?)-?{HEATING}"))
FRONT = rf"{IN} (?P<room>.+?) (?:(?:das|die|den|der|meine?) )?{HEATING}"
WARMTH = r"(?:(?:die|eine) )?(?:raum|zimmer|soll)?temperatur"
WARMTHS = (WARMTH, rf"{WARMTH} {IN} (?P<room>.+?)", rf"{IN} (?P<room>.+?) {WARMTH}")
VERB = r"(?:(?:stelle?|setze?|drehe?|mache?|schalte?|regele?|regle) )?"
END = r"(?: (?:stellen|setzen|drehen|schalten|einstellen|regeln|ein))?"
TO = r"(?:auf|of|off)"           # "auf" is often recognised as an English word before "Eco"
NUMBER = r"(?P<degrees>\d{1,2})(?: (?:komma )?(?P<tenth>\d))?"
UNIT = r" grad(?: celsius)?"
# "aus" is also recognised as "raus".
STATE = rf"(?:{TO} )?(?P<state>an|ein|aus|raus|ab)(?: ?(?:machen|schalten|stellen|drehen))?"
MIN_SPOKEN = 10                  # "Heizung auf 3" means a level, not degrees


def patterns(devices, *endings: str) -> tuple[re.Pattern, ...]:
    return tuple(re.compile(f"{VERB}{device} {ending}") for ending in endings for device in devices)


SETTING = (*patterns((*DEVICES, FRONT, *WARMTHS), rf"{TO} {NUMBER}{UNIT}{END}"),
           *patterns((HEATING, rf"(?:das|die|den) {HEATING}", WARMTH), rf"{TO} {NUMBER}{UNIT} {IN} (?P<room>.+?){END}"))
SHORT_SETTING = patterns((*DEVICES, FRONT), rf"{TO} {NUMBER}{END}")
SWITCH = (*patterns((*DEVICES, FRONT), STATE),
          *patterns((HEATING, rf"(?:das|die|den) {HEATING}"), rf"(?P<state>an|ein|aus|raus|ab) {IN} (?P<room>.+)"))
PRESET = patterns((*DEVICES, FRONT), rf"{TO} (?P<preset>.+?){END}")


def room_names(spoken: str) -> list[str]:
    """Possible names of a room; "Küchenheizung" and "Gästezimmersheizung" contain joining letters."""
    return list(dict.fromkeys((spoken, *(spoken.removesuffix(end) for end in ("n", "s", "en")))))


def thermostat_command(text: str) -> tuple[str, object, str | None] | None:
    """Operation, value and named room; an unknown room or preset is left to the caller."""
    sentence = " ".join(word for word in POLITE.sub("", words(text)).split() if word not in FILLERS)

    def match(choices):
        return next((found for pattern in choices if (found := pattern.fullmatch(sentence))), None)

    if found := match(SETTING) or match(SHORT_SETTING):
        degrees, room = int(found["degrees"]) + int(found["tenth"] or 0) / 10, found.groupdict().get("room")
        return ("set_temperature", degrees, room) if degrees >= MIN_SPOKEN or " grad" in sentence else None
    if found := match(SWITCH):
        return "turn_on" if found["state"] in {"an", "ein"} else "turn_off", None, found.groupdict().get("room")
    if found := match(PRESET):
        return "set_preset_mode", found["preset"], found.groupdict().get("room")
    return None
