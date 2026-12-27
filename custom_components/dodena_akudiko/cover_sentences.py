"""Fixed German sentences for blinds and shutters that need no language model."""
import re

from .sentences import IN, words

# words() writes "ß" as "ss".
COVER = r"(?:(?:den|die|das|alle|der) )?(?:rol+os?|rol+läden|rol+laden|jalousien?|raffstores?|vorhang|vorhänge|markisen?)"
VERB = r"(?:(?:mache?|fahre?|fährst du|ziehe?|lasse?|schliesse?|öffne?|stelle?|setze?) )?"
UP, DOWN = r"hoch|rauf|auf|nach oben|öffnen|offen|ganz auf", r"runter|herunter|zu|nach unten|schliessen|ganz zu"
STATE = rf"(?P<state>{UP}|{DOWN}|stopp?|anhalten)(?: ?(?:machen|fahren|ziehen|lassen))?"
PERCENT = r"auf (?P<percent>\d{1,3}) prozent"
END = rf"(?:{STATE}|{PERCENT})"
SENTENCES = tuple(re.compile(pattern) for pattern in (
    rf"{VERB}{COVER}(?: {IN} (?P<room>.+?))? {END}",       # Rollo (im Bad) runter
    rf"{VERB}{COVER} {END} {IN} (?P<room>.+)",             # Rollo runter im Bad
    rf"{VERB}{IN} (?P<room>.+?) {COVER} {END}",            # im Bad die Rollos runter
    rf"(?P<verb>öffne|schliesse?|stopp?e?) {COVER}(?: {IN} (?P<room>.+))?",
))


def cover_command(text: str) -> tuple[str, int | None, str | None] | None:
    """Operation, position (100 is open) and named room."""
    sentence = words(text)
    for pattern in SENTENCES:
        if (match := pattern.fullmatch(sentence)) is None:
            continue
        found = match.groupdict()
        if percent := found.get("percent"):
            return ("set_position", int(percent), found.get("room")) if int(percent) <= 100 else None
        state = found.get("state") or found.get("verb")
        if state.startswith("stop") or state == "anhalten":
            operation = "stop"
        else:
            operation = "open" if state.startswith("öffne") or re.fullmatch(UP, state) else "close"
        return operation, None, found.get("room")
    return None
