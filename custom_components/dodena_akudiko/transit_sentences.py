"""German questions about buses and trains that need no language model."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re

from .reminder_sentences import WHEN, due
from .sentences import words

VEHICLE = (r"(?:(?:schul|linien|schnell|nacht|ruf)?bus(?:se)?|zug|züge|bahn|bahnen|(?:s|u|regional|strassen|stadt) ?bahn(?:en)?|"
           r"regionalexpress|tram|ice|intercity|verbindung(?:en)?)")
VEHICLES = re.compile(rf"\b{VEHICLE}\b")
BUS = re.compile(r"bus")
TIME = re.compile(rf"\b{WHEN}(?!\w)")
FROM_HOUR = re.compile(r"\b(?:ab|gegen|nach|so um)(?= \d{1,2}(?:[:.]\d{2})?(?: uhr\b))")
ANY_TIME = re.compile(r"\b(?:\d{1,2}[:.]\d{2}|\d{1,2} uhr|halb|viertel|morgen|übermorgen|früh|vormittags?|mittags?|nachmittags?|abends?|nachts?|"
                      r"montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|wochenende|täglich|immer|gestern|(?:zu)?letzte[rn]?)\b")
TO = r"(?:nach|zur|zum|zu|ins|in die|in den|in das|bis)"
FROM = r"(?:von|vom|ab)"
ROUTES = tuple(re.compile(pattern) for pattern in (
    rf"\b{FROM} (?P<origin>(?!\b{TO}\b(?! hause)).+?) {TO} (?P<destination>.+)",       # von Altstadt nach Neustadt
    rf"\b{TO} (?P<destination>.+?) {FROM} (?P<origin>.+)",                              # nach Neustadt von Altstadt
    rf"\b{TO} (?P<destination>.+)",
))
# Words around the names of places that belong to the question.
AROUND = frozenset("der die das dem den ein eine einen einem einer mein meine meinem meiner unser unsere unserem unserer noch heute gerade los ab an "
                   "fahren fahre fährt gehen gehe geht losfahren losgehen loslaufen abfahren weg hin kommen komme mit muss müssen "
                   "denn eigentlich als nächstes nächste nächster nächsten schnellsten gibt es und bitte nehmen verspätung pünktlich "
                   "rechtzeitig unterwegs".split())
HOME = "zuhause"
HOMES = frozenset({"zu hause", "zuhause", "hause", "daheim", "uns", "mir"})
# Everything before the names of the places. What is left over is the name of a person.
LEAD = frozenset("wann um wie viel wieviel uhr welcher welche welches welchen was fährt fahren fahre fährst geht gehen gehe kommt kommen komme "
                 "startet der die das dem den ein eine einen einem es gibt nächste nächster nächsten nächstes danach heute noch denn eigentlich "
                 "als und aber sag sage mir uns ich wir man du muss müssen los mit am schnellsten ist hat habe haben verspätung pünktlich "
                 "spätestens hin weg gerade für überhaupt direkt direkte direkter".split())
LEAVE = re.compile(r"\bwann (?:muss|müssen|soll|sollen|sollte|sollten)\b.*\b(?:los|losfahren|losgehen|loslaufen|weg|aus dem haus)\b")
ASKS = re.compile(r"(?:(?:und|aber|der|die|das|sage? mir) )*(?:wann|welche[nrs]?|wie|um wie ?viel|wieviel|fährt|fahren|geht|kommt|gibt|hat|ist|nächste[rn]?)\b")
FOLLOWS = re.compile(rf"(?:(?:und|aber) )?(?:(?:wann|welcher) )?(?:(?:fährt|geht|kommt|ist) )?(?:(?:der|die|das) )?(?:{VEHICLE} )?"
                     rf"(?:danach|darauf|später|nächste[rn]?|übernächste[rn]?)(?: {VEHICLE})?(?: danach)?|"
                     rf"(?:gibt es|fährt|geht)(?: (?:noch|auch))* (?:eine?n? )?spätere[rnms]?(?: {VEHICLE})?")
MOST_WORDS = 6             # of the name of a place
LONGEST = 200              # characters of a question


@dataclass(frozen=True)
class Trip:
    """What was asked. Without an origin the way begins at home or where the named person is.

    The destination is only missing if somebody asks when a person has to leave."""
    destination: str
    origin: str = ""
    person: str = ""               # "annas", as it was said
    at: datetime | None = None     # earliest departure, otherwise now
    arrive: bool = False           # "at" is the latest arrival instead
    bus: bool = False              # a bus was asked for, not any connection
    leave: bool = False            # when to leave the house
    sure: bool = True              # certainly about buses and trains


def place(text: str) -> str:
    """Name of a place without the words around it."""
    found = text.split()
    while found and found[0] in AROUND:
        found.pop(0)
    while found and found[-1] in AROUND:
        found.pop()
    name = " ".join(found)
    return HOME if name in HOMES or not name and "hause" in text.split() else name


def goes_on(text: str) -> bool:
    """"Und der danach?" is only understood after an answer about a connection."""
    return len(text) <= LONGEST and FOLLOWS.fullmatch(words(text).replace("-", " ")) is not None


def transit_question(text: str, now: datetime) -> Trip | None:
    """None if the sentence is about something else, or if only the language model can understand it."""
    if len(text) > LONGEST:
        return None
    sentence = words(text).replace("-", " ")
    leaves, vehicle = LEAVE.search(sentence), VEHICLES.search(sentence)
    if not leaves and not (vehicle and ASKS.match(sentence)):
        return None
    sentence, at = FROM_HOUR.sub("um", sentence), None
    if match := TIME.search(sentence):
        if (at := due(match.groupdict(), now)) is None:
            return None
        sentence = " ".join((sentence[:match.start()] + " " + sentence[match.end():]).split())
    if ANY_TIME.search(sentence):
        return None                         # "morgen früh" or "immer montags" is not one point in time
    # "mit dem Bus" may stand anywhere, also behind the place.
    sentence = " ".join(re.sub(rf"\bmit (?:dem |der |einem |einer )?{VEHICLE}\b", " ", sentence).split())
    route = next((match for pattern in ROUTES if (match := pattern.search(sentence))), None)
    lead = sentence[:route.start()] if route else sentence
    destination = place(VEHICLES.sub(" ", route["destination"])) if route else ""
    origin = place(route["origin"]) if route and "origin" in route.groupdict() else ""
    if route and not destination:
        return None
    if max(len(destination.split()), len(origin.split())) > MOST_WORDS:
        return None
    person = [word for word in VEHICLES.sub(" ", lead).split() if word not in LEAD]
    if len(person) > 2 or not route and not (leaves and person):
        return None
    return Trip(destination, "" if origin == HOME else origin, " ".join(person), at,
                bus=bool(vehicle and BUS.search(vehicle[0])), leave=bool(leaves), sure=bool(vehicle))
