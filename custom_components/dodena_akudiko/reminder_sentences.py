"""Fixed German sentences for reminders at a certain time that need no language model."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
import re

from homeassistant.util import dt as dt_util

from .dodena.values import WEEKDAYS
from .number_words import MONTHS
from .sentences import FILLERS

NUMBERS = {name: number for number, names in enumerate((
    ("ein", "eine", "einer", "einem"), ("zwei",), ("drei",), ("vier",), ("fünf",), ("sechs",), ("sieben",), ("acht",), ("neun",),
    ("zehn",), ("elf",), ("zwölf",)), 1) for name in names} | {"fünfzehn": 15, "zwanzig": 20, "dreißig": 30, "vierzig": 40,
                                                              "fünfundvierzig": 45}
UNITS = {"sekunde": 1, "minute": 60, "stunde": 3600, "tag": 86400, "woche": 604800}
SPECIAL = {"einer viertelstunde": 15, "einer halben stunde": 30, "einer dreiviertelstunde": 45, "eineinhalb stunden": 90,
           "anderthalb stunden": 90, "zweieinhalb stunden": 150}
COUNT = r"\d{1,3}|" + "|".join(NUMBERS)
DAY_NAMES = {name.casefold(): number for number, name in enumerate(WEEKDAYS)}
DELAY = (rf"in (?:(?P<special>{'|'.join(SPECIAL)})|(?P<count>{COUNT}) (?P<unit>sekunde|minute|stunde|tag|woche)(?:n|en)?"
         rf"(?: und (?P<more>{COUNT}) minuten?)?)")
CLOCK = (rf"(?:(?P<day>heute|morgen|übermorgen|am (?:{'|'.join(DAY_NAMES)})) ?(?P<part>früh|morgen|vormittag|mittag|nachmittag|abend)? )?"
         r"um (?P<hour>\d{1,2})(?:[:.](?P<minute>\d{2}))?(?: uhr(?: (?P<minute_after>\d{1,2}))?)?")
WHEN = rf"(?:{DELAY}|{CLOCK})"
# A date on its own, also without a time: "am 6. Januar", "heute Abend"
DAY = (rf"(?:am (?P<date>\d{{1,2}}) (?P<month>{'|'.join(MONTHS)}|\d{{1,2}})(?: (?P<year>20\d\d))?|"
       rf"(?:am )?(?P<name>heute|morgen|übermorgen|{'|'.join(DAY_NAMES)})(?: (?P<part>früh|morgen|vormittag|mittag|nachmittag|abend))?)")
HOUR = r"(?:um )?(?P<hour>\d{1,2})(?:[:.](?P<minute>\d{2})(?: uhr)?| uhr(?: (?P<minute_after>\d{1,2}))?)|um (?P<bare>\d{1,2})"
ANY_DELAY, ANY_DAY, ANY_HOUR = (re.compile(rf"(?<!\S)(?:{pattern})(?!\S)", re.IGNORECASE) for pattern in (DELAY, DAY, HOUR))
REMIND = re.compile(r"erinner[en]? (?P<who>mich|[^\W\d_]+)(?:,? (?P<rest>.+))?", re.IGNORECASE)
NOBODY = frozenset("uns alle jeden daran dran an am um in heute morgen übermorgen bitte die der das dich euch sie ihn".split())
# Answers to "Woran soll ich dich erinnern?" that leave it open
NO_MATTER = re.compile(r"(?:(?:das ist|ist) )?egal|(?:an )?nichts(?: bestimmtes)?|(?:einfach|nur) so|weiss ich nicht|weiß ich nicht", re.IGNORECASE)
ONLY_WHEN = re.compile(rf"erinner[en]? mich,? {WHEN}", re.IGNORECASE)
REMIND_ONLY = re.compile(r"(?:kannst du |könntest du )?(?:mich )?erinner[en]?(?: mich)?(?: (?:an|daran|etwas|an etwas))?", re.IGNORECASE)
ABOUT_START = re.compile(r"(?:ans?|am|daran,?|dass) ", re.IGNORECASE)
# "daran Zimmer aufräumen" is a keyword and no clause with "zu".
KEYWORD = re.compile(r"^daran (?!.*(?:\bzu\b|\w+zu\w+en\b))", re.IGNORECASE)
CONDITION = re.compile(r"\b(?:wenn|sobald|falls|bevor|jeden|jede|täglich|immer)\b", re.IGNORECASE)
AGAIN = re.compile(r"^(?:noch ?mal|noch einmal|auch|wieder) ", re.IGNORECASE)
ABOUT = r"(?P<about>(?:ans?|daran,?|dass) .+?)"
SENTENCES = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    rf"erinner[en]? mich,? {WHEN},? {ABOUT}",                         # Erinnere mich in 20 Minuten an die Pizza
    rf"erinner[en]? mich,? {ABOUT},? {WHEN}",                         # Erinnere mich an die Pizza um 18 Uhr
    rf"(?:sage?|gib|gebe) mir {WHEN} bescheid",
))
LIST = re.compile(r"(?:welche|was für) erinnerungen (?:habe ich|gibt es|sind)(?: noch| offen| aktiv| eingetragen)*|"
                  r"habe ich (?:noch )?erinnerungen|(?:(?:zeige?|nenne?|lies) (?:mir )?)?meine erinnerungen(?: vor)?", re.IGNORECASE)
DELETE_ALL = re.compile(r"(?:lösche?|streiche?|entferne?) (?:alle|meine|alle meine) erinnerungen", re.IGNORECASE)
DELETE = re.compile(r"(?:lösche?|streiche?|entferne?) (?:die|meine) erinnerung(?: (?:ans?|daran,?) (?P<about>.+))?", re.IGNORECASE)

# A timer is a reminder that names nothing.
THE_TIMER = r"(?:ein|einen|der|den|mein|meinen|dein|unser|irgendein)(?: (?:laufende[rn]?|aktuelle[rn]?|aktive[rn]?))? timer"
STILL = r"(?: (?:noch|gerade|denn|eigentlich|schon))*"
TIMERS = re.compile(
    rf"(?:ist|läuft){STILL} {THE_TIMER}{STILL}(?: (?:aktiv|an|gestellt|eingestellt|gesetzt|am laufen))?|"
    rf"(?:hab|habe|haben) (?:ich|wir){STILL} {THE_TIMER}(?: (?:gestellt|laufen|eingestellt|gesetzt|an))?|"
    rf"(?:laufen|sind|gibt es){STILL} (?:timer|{THE_TIMER})(?: (?:aktiv|an|gestellt))?|"
    r"welche timer (?:laufen|sind|gibt es|habe ich)(?: (?:noch|gerade|aktiv|an|gestellt))*|"
    rf"wie (?:lange|viel zeit)(?: (?:läuft|geht|dauert|hat|braucht|ist))?{STILL}(?: {THE_TIMER}| auf dem timer)?{STILL}"
    r"(?<=timer)(?: noch)?|"
    rf"(?:wann|um wie viel uhr) (?:ist|klingelt|endet|läuft){STILL} {THE_TIMER}(?: (?:um|ab|fertig|abgelaufen|zu ende))?", re.IGNORECASE)
STOP_TIMER = re.compile(
    rf"(?:lösche?|stoppe?|beende|deaktiviere?|entferne?|streiche?|storniere) (?P<which>(?:alle|die) timer|{THE_TIMER})|"
    rf"(?:schalte?|mache?|stelle?|brich|breche) (?P<other>(?:alle|die) timer|{THE_TIMER}) (?:aus|ab)|"
    r"(?P<short>alle )?timer (?:aus|ab|stopp?|stoppen|löschen|beenden|abbrechen|ausschalten|ausmachen|deaktivieren)", re.IGNORECASE)


# "Stelle den Timer auf 40 Minuten", "Timer 5 Minuten", "10-minütiger Timer"
LENGTHS = {"eine viertelstunde": 15, "eine halbe stunde": 30, "eine dreiviertelstunde": 45, "eineinhalb stunden": 90, "anderthalb stunden": 90,
           "zweieinhalb stunden": 150} | {name: minutes for name, minutes in SPECIAL.items()}
LENGTH = (rf"(?:(?P<special>{'|'.join(LENGTHS)})|(?P<count>{COUNT}) (?P<unit>sekunde|minute|stunde)(?:n|en)?"
          rf"(?:(?: und)? (?P<more>{COUNT}) (?P<smaller>minute|sekunde)n?)?)")
START = r"(?:(?:stelle?|starte?|setze?|mache?|beginne?) )?(?:mir )?(?:(?:den|einen|ein|meinen) )?(?:neuen )?"
START_TIMER = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    rf"{START}timer (?:(?:auf|für|von|über|mit|in) )?{LENGTH}(?: (?:an|ein|stellen|starten|setzen|einstellen))?",
    rf"{START}{LENGTH} timer(?: (?:an|ein|stellen|starten|setzen|einstellen))?",
    rf"{START}(?P<count>\d{{1,3}})[ -]?(?P<unit>minute|stunde|sekunde)ntimer(?: (?:an|stellen|starten))?",
    rf"{START}(?P<count>\d{{1,3}})[ -]?(?P<unit>minüt|stünd|sekünd)igen? timer(?: (?:an|stellen|starten))?"))
TIMER_ONLY = re.compile(rf"{START}timer(?: (?:an|stellen|starten|setzen|einstellen))?", re.IGNORECASE)
ROOTS = {"minüt": "minute", "stünd": "stunde", "sekünd": "sekunde"}
HOW_LONG = "Wie lange soll der Timer laufen?"


@dataclass(frozen=True)
class Order:
    operation: str                  # "add", "ask", "list", "delete", "timer", "timers" or "stop timer"
    about: str = ""                 # as spoken, e.g. "an die Pizza"; for "delete" the words to look for
    due: datetime | None = None
    everything: bool = False
    person: str = ""                # who shall be reminded, as spoken; empty for the one who is asking
    question: str = ""              # what "ask" has to ask for


def spoken(text: str) -> str:
    """Sentence without filler words and marks, but with its capital letters."""
    found = re.findall(r"\d{1,2}[:.]\d{2}(?!\d)|[\w-]+|,", text)
    return " ".join(word for word in found if word.casefold() not in FILLERS).replace(" ,", ",").strip(", ")


def amount(word: str) -> int:
    return NUMBERS.get(word.casefold()) or int(word)


def length_of(parts: dict) -> timedelta:
    """Duration of a timer."""
    if special := parts.get("special"):
        return timedelta(minutes=LENGTHS[special.casefold()])
    unit = parts["unit"].casefold()
    seconds = amount(parts["count"]) * UNITS[ROOTS.get(unit, unit)]
    return timedelta(seconds=seconds + (amount(parts["more"]) * UNITS[parts["smaller"].casefold()] if parts.get("more") else 0))


def timer_order(sentence: str, now: datetime) -> Order | None:
    for pattern in START_TIMER:
        if match := pattern.fullmatch(sentence):
            return Order("timer", due=now + length_of(match.groupdict()))
    return Order("ask", question=HOW_LONG) if TIMER_ONLY.fullmatch(sentence) else None


def taken(pattern: re.Pattern, text: str) -> tuple[re.Match | None, str]:
    """First match in a text, and the text without it."""
    if (match := pattern.search(text)) is None:
        return None, text
    return match, " ".join(f"{text[:match.start()]} {text[match.end():]}".split()).strip(", ")


def day_of(match: re.Match, now: datetime) -> date | None:
    """Day of a match of DAY, None if it does not exist."""
    if name := (match["name"] or "").casefold():
        ahead = {"heute": 0, "morgen": 1, "übermorgen": 2}.get(name)
        return now.date() + timedelta(days=(DAY_NAMES[name] - now.weekday()) % 7 if ahead is None else ahead)
    month = match["month"].casefold()
    number = int(month) if month.isdigit() else MONTHS.index(month) + 1
    try:
        found = date(int(match["year"] or now.year), number, int(match["date"]))
        return found if match["year"] or found >= now.date() else found.replace(year=now.year + 1)
    except ValueError:
        return None


def free_order(sentence: str, now: datetime) -> Order | None:
    """Reminder whose parts may stand in any order, also for another person. What is missing is asked for."""
    if REMIND_ONLY.fullmatch(sentence):
        return Order("ask", question="Woran soll ich dich erinnern, und wann?")
    match = REMIND.fullmatch(sentence)
    if match is None or match["who"].casefold() in NOBODY:
        return None
    person = "" if match["who"].casefold() == "mich" else match["who"]
    whom, rest = person or "dich", match["rest"] or ""
    delay, rest = taken(ANY_DELAY, rest)
    day, rest = (None, rest) if delay else taken(ANY_DAY, rest)
    hour, rest = (None, rest) if delay else taken(ANY_HOUR, rest)
    about = AGAIN.sub("", rest)
    if about and not ABOUT_START.match(f"{about} "):
        return None                         # the language model finds the words for it
    about = "" if about.casefold() in ("an", "ans", "daran", "dass") else KEYWORD.sub("", about)
    if not about:
        when = ", und wann" if not (delay or hour) else ""
        return Order("ask", person=person, question=f"Woran soll ich {whom} erinnern{when}?")
    if delay:
        return Order("add", about, due(delay.groupdict(), now), person=person)
    when = day_of(day, now) if day else None
    if day and when is None:
        return None
    if hour is None:
        question = f"Um wie viel Uhr soll ich {whom} erinnern?" if day else f"Wann soll ich {whom} erinnern?"
        return Order("ask", person=person, question=question)
    number, minute = int(hour["hour"] or hour["bare"]), int(hour["minute"] or hour["minute_after"] or 0)
    if day and (day["part"] or "").casefold() in ("nachmittag", "abend") and number < 12:
        number += 12
    if number > 23 or minute > 59:
        return None
    at = datetime.combine(when or now.date(), time(number, minute), dt_util.get_default_time_zone())
    weekday = day is not None and (day["name"] or "").casefold() in DAY_NAMES
    if at <= now and (day is None or weekday):
        at = datetime.combine(at.date() + timedelta(days=7 if weekday else 1), at.time(), at.tzinfo)
    return Order("add", about, at, person=person)


def completed(before: str, answer: str) -> str:
    """The sentence that lacked something, together with the answer to the question about it."""
    said = spoken(answer)
    if re.match(r"\d{1,2}(?:[:.]\d{2})?(?: uhr.*)?$", said, re.IGNORECASE):
        said = f"um {said}"
    elif REMIND_ONLY.fullmatch(before) or REMIND.fullmatch(before) and not ABOUT_START.search(before.partition(" ")[2].partition(" ")[2]):
        # What somebody shall be reminded of is often said without "an".
        rest = taken(ANY_HOUR, taken(ANY_DAY, taken(ANY_DELAY, said)[1])[1])[1]
        if rest and not ABOUT_START.match(rest):
            said = said.replace(rest, f"daran {rest}", 1)
    start = "Erinnere mich" if REMIND_ONLY.fullmatch(before) else before
    return f"{start} {said}"


def without_reason(before: str, answer: str, now: datetime) -> Order | None:
    """Reminder of a sentence that only names a time, if the answer leaves open what it is about."""
    at = due(match.groupdict(), now) if NO_MATTER.fullmatch(spoken(answer)) and (match := ONLY_WHEN.fullmatch(before)) else None
    return Order("add", due=at) if at else None


def due(parts: dict, now: datetime) -> datetime | None:
    """Time of a match, None if it does not exist."""
    if special := parts["special"]:
        return now + timedelta(minutes=SPECIAL[special.casefold()])
    if parts["count"]:
        seconds = amount(parts["count"]) * UNITS[parts["unit"].casefold()] + (amount(parts["more"]) * 60 if parts["more"] else 0)
        return now + timedelta(seconds=seconds)
    hour, minute = int(parts["hour"]), int(parts["minute"] or parts["minute_after"] or 0)
    if (parts["part"] or "").casefold() in ("nachmittag", "abend") and hour < 12:
        hour += 12
    if hour > 23 or minute > 59:
        return None
    name = (parts["day"] or "").casefold().removeprefix("am ")
    ahead = {"": 0, "heute": 0, "morgen": 1, "übermorgen": 2}.get(name)
    if ahead is None:
        ahead = (DAY_NAMES[name] - now.weekday()) % 7
    result = datetime.combine(now.date() + timedelta(days=ahead), time(hour, minute), dt_util.get_default_time_zone())
    if result <= now and name in ("", *DAY_NAMES):
        # Without a day the next such time is meant.
        result = datetime.combine(result.date() + timedelta(days=7 if name else 1), result.time(), result.tzinfo)
    return result


def reminder_order(text: str, now: datetime) -> Order | None:
    """Order of a fixed sentence; conditions are left to the language model."""
    sentence = spoken(text)
    if LIST.fullmatch(sentence):
        return Order("list")
    if TIMERS.fullmatch(sentence):
        return Order("timers")
    if match := STOP_TIMER.fullmatch(sentence):
        return Order("stop timer", everything=any((part or "").casefold().startswith(("alle", "die ")) for part in match.groups()))
    if DELETE_ALL.fullmatch(sentence):
        return Order("delete", everything=True)
    if match := DELETE.fullmatch(sentence):
        return Order("delete", match["about"] or "")
    if CONDITION.search(sentence):
        return None
    if order := timer_order(sentence, now):
        return order
    for pattern in SENTENCES:
        if (match := pattern.fullmatch(sentence)) and (at := due(match.groupdict(), now)):
            return Order("add", KEYWORD.sub("", match.groupdict().get("about") or ""), at)
    return free_order(sentence, now)
