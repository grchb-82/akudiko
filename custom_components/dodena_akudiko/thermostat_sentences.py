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
IN_MODE = r"(?:(?:in den|in|im|mit|auf|of|off) )?"
MODE = r"(?:(?:den|die|das) )?(?:modus|voreinstellung|betriebsart)"
# "Heizung an, Schlafmodus"
ON_WITH_PRESET = patterns((*DEVICES, FRONT), rf"(?:an|ein) {IN_MODE}(?P<preset>.+?)")
# "Thermostat, Modus Schlaf", "Heizung im Bad in den Nachtmodus", "Voreinstellung Schlaf"
NAMED_PRESET = (*patterns((*DEVICES, FRONT), rf"{IN_MODE}{MODE} (?P<preset>.+?){END}",
                          rf"{IN_MODE}(?P<preset>[\w-]+modus){END}"),
                re.compile(rf"{VERB}(?:(?:die|eine) )?voreinstellung (?:{IN} (?P<room>.+?) )?(?:{TO} )?(?P<preset>.+?){END}"))
PRESET = patterns((*DEVICES, FRONT), rf"{TO} (?P<preset>.+?){END}")


# Remarks and wishes that change the setpoint by some degrees
HOW_MUCH = (r"(?:(?:noch )?(?:um )?(?P<degrees>\d|ein|eine|einen|zwei|drei)(?P<half> ?(?:halbe?s?|,5|komma 5))? grad |"
            r"(?:noch )?(?:etwas|ein bisschen|ein wenig|viel) |noch )?")
LITTLE = r"(?:(?:etwas|ein bisschen|viel|so) )?"
FEELINGS = r"(?P<feeling>kalt|kühl|warm|heiss)"
# "Es ist warm" is only a remark, "Es ist zu warm" is a wish.
FEELING = tuple(re.compile(pattern) for pattern in (
    rf"(?:mir|uns) (?:ist|wird) (?:es )?{LITTLE}(?:zu )?{FEELINGS}", rf"(?:(?:es|das) )?(?:ist|wird) (?:(?:es|mir|uns) )*{LITTLE}zu {FEELINGS}",
    rf"{LITTLE}zu {FEELINGS}"))
CHANGED = r"(?P<change>höher|wärmer|niedriger|tiefer|kälter|kühler|runter|hoch)(?: (?:stellen|drehen|machen))?"
WARMER = (*patterns((*DEVICES, FRONT, *WARMTHS), rf"{HOW_MUCH}{CHANGED}"),
          re.compile(rf"{VERB}(?:es |hier )*{HOW_MUCH}(?P<change>wärmer|kälter|kühler)"))
COLDER = {"niedriger", "tiefer", "kälter", "kühler", "runter", "warm", "heiss"}
AMOUNTS = {"ein": 1, "eine": 1, "einen": 1, "zwei": 2, "drei": 3}
MOST_AT_ONCE = 5                 # degrees


def warmth_command(text: str) -> tuple[float, str | None] | None:
    """Degrees by which the setpoint shall change, and the named room: "Mir ist kalt" means one degree more."""
    sentence = " ".join(word for word in POLITE.sub("", words(text)).split() if word not in FILLERS)
    if match := next((found for pattern in FEELING if (found := pattern.fullmatch(sentence))), None):
        return None if text.rstrip().endswith("?") else (-1.0 if match["feeling"] in COLDER else 1.0, None)
    for pattern in WARMER:
        if match := pattern.fullmatch(sentence):
            spoken = match["degrees"]
            degrees = float(AMOUNTS.get(spoken, spoken or 1))
            if match["half"]:
                degrees = 0.5 if spoken in ("ein", "eine", "einen") else degrees + 0.5
            if not 0 < degrees <= MOST_AT_ONCE:
                return None
            room = match.groupdict().get("room")
            if room and "grad" in room.split():
                return None
            return -degrees if match["change"] in COLDER else degrees, room
    return None


def room_names(spoken: str) -> list[str]:
    """Possible names of a room; "Küchenheizung" and "Gästezimmersheizung" contain joining letters."""
    return list(dict.fromkeys((spoken, *(spoken.removesuffix(end) for end in ("n", "s", "en")))))


def thermostat_command(text: str) -> tuple[str, object, str | None] | None:
    """Operation, value and named room; an unknown room or preset is left to the caller.

    "turn_on" with a value means that this preset is chosen as well.
    """
    sentence = " ".join(word for word in POLITE.sub("", words(text)).split() if word not in FILLERS)

    def match(choices):
        return next((found for pattern in choices if (found := pattern.fullmatch(sentence))), None)

    if found := match(SETTING) or match(SHORT_SETTING):
        degrees, room = int(found["degrees"]) + int(found["tenth"] or 0) / 10, found.groupdict().get("room")
        return ("set_temperature", degrees, room) if degrees >= MIN_SPOKEN or " grad" in sentence else None
    if found := match(SWITCH):
        return "turn_on" if found["state"] in {"an", "ein"} else "turn_off", None, found.groupdict().get("room")
    if found := match(ON_WITH_PRESET):
        return "turn_on", found["preset"], found.groupdict().get("room")
    if found := match(NAMED_PRESET) or match(PRESET):
        return "set_preset_mode", found["preset"], found.groupdict().get("room")
    return None
