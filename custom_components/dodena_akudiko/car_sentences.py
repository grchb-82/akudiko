"""Questions about the car that need no language model: how full it is, how far it gets, whether it reports a fault."""
import re

from .sentences import LONGEST, is_question, words

BATTERY, RANGE, FAULT = "battery", "range", "fault"
CAR = re.compile(r"\b(?:(?:elektro)?autos?|wagens?|pkw|fahrzeugs?|e auto)\b")
TOPICS = (
    (BATTERY, re.compile(r"\b(?:lade ?stand|ladezustand|akku\w*|batterie\w*|geladen|voll|leer)\b")),
    (RANGE, re.compile(r"\b(?:reichweite|wie weit (?:komm|kann|fähr|fahr|reich)\w*|wie viele kilometer)\b")),
    (FAULT, re.compile(r"\b(?:fehler\w*|warnung(?:en)?|störung(?:en)?|problem\w*|kaputt|in ordnung|defekt)\b")),
)
# "Wann ist das Auto voll?" and "Wie weit ist es mit dem Auto nach Ulm?" ask for something else.
OTHER_MATTER = re.compile(r"\b(?:wann|warum|wieso|wie lange|gestern|morgen|heute früh|letzte\w*|bescheid|erinner\w*|nach|bis|kostet|kosten|lade (?:das|den)|"
                          r"starte?|stopp\w*|beende|waschen|werkstatt|termin|schlüssel)\b")
SHORT = 6          # words of an answer such as "Nein, vom Nissan Leaf"


def topic(text: str) -> str | None:
    """What somebody wants to know, whether the car is named or not."""
    sentence = words(text).replace("-", " ")
    if len(text) > LONGEST:
        return None
    asks = is_question(text) or sentence.startswith(("ladestand", "lade stand", "reichweite", "akkustand", "akku", "zeig", "sag"))
    if not asks or OTHER_MATTER.search(sentence):
        return None
    return next((name for name, pattern in TOPICS if pattern.search(sentence)), None)


def names_car(text: str, known: set[str]) -> bool:
    """Whether the sentence names a car, by a general word or by its own name."""
    sentence = words(text).replace("-", " ")
    return CAR.search(sentence) is not None or bool(known & {part for word in sentence.split() for part in (word, word.removesuffix("s"))})


def is_short(text: str) -> bool:
    return len(words(text).split()) <= SHORT
