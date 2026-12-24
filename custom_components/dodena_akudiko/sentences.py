"""Fixed German sentences that need no language model."""
import re

FILLERS = {"akudiko", "bitte", "computer", "doch", "hier", "jetzt", "mal"}
VERB = r"(?:(?:mache?|schalte?) )?"
LIGHT = r"(?:(?:das|die|alle) )?(?:licht|lichter|lampen|beleuchtung)"
STATE = r"(?P<state>an|ein|aus)(?: ?(?:machen|schalten))?"
IN = r"(?:im|in der|in dem|in den|in(?! de[rmn] ))"
SENTENCES = tuple(re.compile(pattern) for pattern in (
    rf"{VERB}{LIGHT}(?: {IN} (?P<room>.+))? {STATE}",       # Licht (in der Küche) aus
    rf"{VERB}{LIGHT} {STATE} {IN} (?P<room>.+)",            # Licht aus in der Küche
    rf"{VERB}{IN} (?P<room>.+?) {LIGHT} {STATE}",            # in der Küche das Licht aus
    rf"{VERB}(?:das )?(?P<room>\S+?) ?licht {STATE}",       # Küchenlicht aus, Küche Licht aus
))


def light_command(text: str) -> tuple[str, list[str]] | None:
    """Operation and possible names of the room; no name means the room of the pod.

    The names are only candidates. A sentence that merely looks similar yields a
    name that no room has, and is left to the language model.
    """
    words = [word for word in re.findall(r"[\w-]+", text.casefold()) if word not in FILLERS]
    sentence, rooms, operation = " ".join(words), [], None
    for pattern in SENTENCES:
        if match := pattern.fullmatch(sentence):
            operation = "turn_off" if match["state"] == "aus" else "turn_on"
            room = match.groupdict().get("room")
            if room is None:
                return operation, []
            # "Küchenlicht" and "Dielenlicht" contain a joining n.
            rooms += [room, room.removesuffix("n")]
    return (operation, list(dict.fromkeys(rooms))) if operation else None
