"""Fixed German sentences for reminders at a certain time that need no language model."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta
import re

from homeassistant.util import dt as dt_util

from .dodena.values import WEEKDAYS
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
ABOUT = r"(?P<about>(?:ans?|daran,?|dass) .+?)"
SENTENCES = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    rf"erinner[en]? mich,? {WHEN}(?:,? {ABOUT})?",                    # Erinnere mich in 20 Minuten an die Pizza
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


@dataclass(frozen=True)
class Order:
    operation: str                  # "add", "list", "delete", "timers" or "stop timer"
    about: str = ""                 # as spoken, e.g. "an die Pizza"; for "delete" the words to look for
    due: datetime | None = None
    everything: bool = False


def spoken(text: str) -> str:
    """Sentence without filler words and marks, but with its capital letters."""
    found = re.findall(r"\d{1,2}[:.]\d{2}(?!\d)|[\w-]+|,", text)
    return " ".join(word for word in found if word.casefold() not in FILLERS).replace(" ,", ",").strip(", ")


def amount(word: str) -> int:
    return NUMBERS.get(word.casefold()) or int(word)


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
    if re.search(r"\b(?:wenn|sobald|falls|bevor|jeden|täglich)\b", sentence, re.IGNORECASE):
        return None
    for pattern in SENTENCES:
        if (match := pattern.fullmatch(sentence)) and (at := due(match.groupdict(), now)):
            return Order("add", match.groupdict().get("about") or "", at)
    return None
