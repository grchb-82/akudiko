"""Fixed German sentences for the thermostat of a room that need no language model."""
import re

from .sentences import IN, words

DEVICE = r"(?:(?:das|die|den|der|meine?) )?(?:thermostat|heizung|heizkörper|heizungsthermostat)"
WARMTH = r"(?:(?:die|eine) )?(?:raum|zimmer|soll)?temperatur"
VERB = r"(?:(?:stelle?|setze?|drehe?|mache?|schalte?|regele?|regle) )?"
END = r"(?: (?:stellen|setzen|drehen|schalten|einstellen|regeln|ein))?"
TO = r"(?:auf|of|off)"           # "auf" is often recognised as an English word before "Eco"
DEGREES = r"(?P<degrees>\d{1,2})(?: (?:komma )?(?P<tenth>\d))? grad(?: celsius)?"
SETTING = tuple(re.compile(pattern) for pattern in (
    rf"{VERB}(?:{DEVICE}|{WARMTH})(?: {IN} (?P<room>.+?))? {TO} {DEGREES}{END}",
    rf"{VERB}(?:{DEVICE}|{WARMTH}) {TO} {DEGREES} {IN} (?P<room>.+?){END}",
    rf"{VERB}{IN} (?P<room>.+?) (?:{DEVICE}|{WARMTH}) {TO} {DEGREES}{END}",
))
SWITCH = tuple(re.compile(pattern) for pattern in (
    rf"{VERB}{DEVICE}(?: {IN} (?P<room>.+?))? (?P<state>an|ein|aus|ab)(?: ?(?:machen|schalten|stellen|drehen))?",
    rf"{VERB}{DEVICE} (?P<state>an|ein|aus|ab) {IN} (?P<room>.+)",
    rf"{VERB}{IN} (?P<room>.+?) {DEVICE} (?P<state>an|ein|aus|ab)(?: ?(?:machen|schalten|stellen|drehen))?",
))
PRESET = tuple(re.compile(pattern) for pattern in (
    rf"{VERB}{DEVICE}(?: {IN} (?P<room>.+?))? {TO} (?P<preset>.+?){END}",
    rf"{VERB}{IN} (?P<room>.+?) {DEVICE} {TO} (?P<preset>.+?){END}",
))


def thermostat_command(text: str) -> tuple[str, object, str | None] | None:
    """Operation, value and named room; an unknown room or preset is left to the caller."""
    sentence = words(text)
    for pattern in SETTING:
        if match := pattern.fullmatch(sentence):
            return "set_temperature", int(match["degrees"]) + int(match["tenth"] or 0) / 10, match["room"]
    for pattern in SWITCH:
        if match := pattern.fullmatch(sentence):
            return "turn_on" if match["state"] in {"an", "ein"} else "turn_off", None, match["room"]
    for pattern in PRESET:
        if match := pattern.fullmatch(sentence):
            return "set_preset_mode", match["preset"], match["room"]
    return None
