"""German questions about buses and trains that need no language model."""
from __future__ import annotations

from dataclasses import dataclass, replace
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
RIDE = r"(?:(?:bus|bahn|zug)?fahrt|fahrzeit|reisezeit|reise)"
# "Wie lange dauert die Fahrt", "Wie lange fahre ich mit dem Bus", "Wie lang ist die Reisezeit"
LASTS = re.compile(rf"wie lange? (?:dauert|dauern|braucht|brauche|brauchen|fährt|fahre|fahren|ist|sind)(?: (?:ich|man|wir|denn|eigentlich))*"
                   rf"(?: (?:der|die|das|eine?))?(?: (?:{RIDE}|{VEHICLE}))?\b")
LASTS_THAT = re.compile(rf"(?:und )?wie lange? (?:dauert|ist|braucht)(?: denn)? (?:das|die|der|es|sie|er)(?: (?:{RIDE}|{VEHICLE}))?(?: denn)?(?: dann)?")
CONNECTION = re.compile(r"\b(?:wann|nächste[nrs]?|schnellste[nrs]?|welche[nrs]?|gibt|lange?|bus|zug|bahn)\b")
BY_CAR = re.compile(r"\b(?:auto|wagen|taxi|fahrrad|rad|fuß|laufen)\b")
# Sentences are in lower case without "ß".
ON_THE_ROAD = re.compile(r"\bmit (?:dem |unserem |meinem )?(?:auto|wagen|taxi|fahrrad|rad)\b|\bzu fu(?:ß|ss)\b")
# "Wann kommt der nächste Bus?" does not say where to. Nothing else may be in such a sentence.
NEXT = frozenset("wann um wie viel uhr und sag sage mir der die das ein eine fährt fahren geht gehen kommt kommen ist welcher welche als "
                 "nächste nächster nächstes nächsten heute noch denn eigentlich da ab los dann".split())
# Before the place in an answer such as "Ich möchte nach Neustadt"
WISH = frozenset("ich wir man möchte möchten will wollen muss müssen fahre fahren gerne gern am liebsten einfach und dann mit".split())
# In a short answer to "Wohin?" these words show that something else is meant.
NO_PLACE = frozenset("an aus ein auf ab lauter leiser licht lampe lampen mache mach schalte stelle öffne schließe spiele zeige zeig sag sage rufe erinnere "
                     "wie was wer wo wann warum wieso welche welcher welches wohin ist sind wird kannst soll nicht nichts egal ja nein".split())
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
    lasts: bool = False            # how long it takes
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


def by_road(text: str) -> bool:
    """Question about a way by car, by bicycle or on foot, which no timetable can answer."""
    sentence = words(text).replace("-", " ")
    return (len(text) <= LONGEST and ON_THE_ROAD.search(sentence) is not None and VEHICLES.search(sentence) is None
            and re.match(r"(?:wie (?:lange?|weit|komme?|viele kilometer)|wann|was ist der (?:schnellste|kürzeste))\b", sentence) is not None
            and re.search(rf"\b{TO} \S", sentence) is not None)


def how_long(text: str) -> bool:
    """"Wie lange dauert das?" is about the connection told last."""
    return len(text) <= LONGEST and LASTS_THAT.fullmatch(words(text).replace("-", " ")) is not None


def without_place(text: str) -> Trip | None:
    """Question about the next bus or train, or how long it takes, that does not say where to."""
    sentence = words(text).replace("-", " ")
    if len(text) > LONGEST or BY_CAR.search(sentence) or ANY_TIME.search(sentence):
        return None
    lasts = re.fullmatch(rf"wie lange? (?:dauert|ist) (?:die|der) (?:{RIDE}|{VEHICLE})", sentence)
    vehicle = VEHICLES.search(sentence)
    if not lasts and not (vehicle and NEXT.issuperset(VEHICLES.sub(" ", sentence).split())
                          and (sentence.startswith(("wann", "um wie", "nächste")) or "nächste" in sentence)):
        return None
    return Trip("", bus=bool(vehicle and BUS.search(vehicle[0])), lasts=bool(lasts))


def about_transit(text: str) -> bool:
    """Any question that names a bus or train."""
    sentence = words(text).replace("-", " ")
    return len(text) <= LONGEST and ASKS.match(sentence) is not None and any(
        not vehicle[0].startswith("verbindung") for vehicle in VEHICLES.finditer(sentence))


def with_place(text: str, asked: Trip) -> Trip | None:
    """The question asked before with the place of an answer such as "Nach Neustadt" or "Neustadt Bahnhof"."""
    sentence = words(text).replace("-", " ")
    route = next((match for pattern in ROUTES if (match := pattern.search(sentence)) and WISH.issuperset(sentence[:match.start()].split())), None)
    if route is None and (NO_PLACE.intersection(sentence.split()) or text.rstrip().endswith("?")):
        return None
    destination = place(route["destination"] if route else sentence)
    origin = place(route["origin"]) if route and "origin" in route.groupdict() else ""
    if not destination or max(len(destination.split()), len(origin.split())) > MOST_WORDS:
        return None
    return replace(asked, destination=destination, origin="" if origin == HOME else origin)


def transit_question(text: str, now: datetime) -> Trip | None:
    """None if the sentence is about something else, or if only the language model can understand it."""
    if len(text) > LONGEST:
        return None
    sentence = words(text).replace("-", " ")
    leaves, vehicle, lasts = LEAVE.search(sentence), VEHICLES.search(sentence), LASTS.match(sentence)
    if lasts and (BY_CAR.search(sentence) or not vehicle and not re.search(rf"\b{RIDE}\b", sentence)):
        return None                         # perhaps by car
    if not leaves and not lasts and not (vehicle and ASKS.match(sentence)):
        return None
    if vehicle and vehicle[0].startswith("verbindung") and not CONNECTION.search(sentence):
        return None                         # to the internet or to a printer
    if lasts:
        sentence = sentence[lasts.end():].strip()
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
                bus=bool(vehicle and BUS.search(vehicle[0])), leave=bool(leaves), lasts=bool(lasts), sure=bool(vehicle or lasts))
