"""German questions about consumption and costs that need no language model."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, timedelta
import re

from .sentences import is_question, words

ELECTRICITY, GRID, FEED_IN, SOLAR, BATTERY, GAS, WATER = TOPICS = (
    "electricity", "grid", "feed_in", "solar", "battery", "gas", "water")
AMOUNT, COST, TOP, NOW = KINDS = ("amount", "cost", "top", "now")
MONTHS = ("januar", "februar", "märz", "april", "mai", "juni", "juli", "august", "september", "oktober", "november", "dezember")

# The first match counts, so what is more exact comes first. "words" has turned every "ß" into "ss".
TOPIC = tuple((topic, re.compile(rf"\b(?:{pattern})\b")) for topic, pattern in (
    (FEED_IN, r"eingespeist|einspeisung|einspeisen|speisen|speist|stromvergütung|einspeisevergütung"),
    (SOLAR, r"solar\w*|photovoltaik\w*|pv|pv anlage|sonnenstrom|solarstrom"),
    (BATTERY, r"hausbatterie|batteriespeicher|stromspeicher|hausspeicher|solarbatterie|solarspeicher"),
    (GRID, r"netzbezug|netzstrom|(?:aus dem|vom) (?:strom)?netz"),
    (GAS, r"gas|erdgas|gasverbrauch|gaskosten"),
    (WATER, r"wasser|trinkwasser|wasserverbrauch|wasserkosten"),
    (ELECTRICITY, r"strom|stromverbrauch|stromkosten|energieverbrauch|energiekosten|kilowattstunden|kwh"),
))
COSTS = re.compile(r"\b(?:\w*kosten|kostet|gekostet|bezahlt|bezahlen|zahlen|teuer|euro|geld|\w*vergütung|verdient)\b")
TOPS = re.compile(r"\b(?:am meisten|meisten|grösste[nr]?|stromfresser|verbraucher)\b")
PRESENT = re.compile(r"\b(?:gerade|jetzt|aktuell\w*|momentan|im moment|zur ?zeit|derzeit)\b")
MORE = re.compile(r"\b(?:mehr|weniger|vergleich|verglichen|gegenüber)\b")
USE = re.compile(r"\b(?:\w*verbrauch\w*|brauche?[nt]?|gebraucht|\w*kosten|kostet|gekostet|bezahlt|bezahlen|zahlen|teuer|\w*ertrag|erzeugt|erzeugen|"
                 r"erzeugung|produziert|produzieren|geliefert|liefert|\w*einspeis\w*|eingespeist|speisen|speist|\w*vergütung|verdient|bezogen|"
                 r"beziehen|\w*bezug|geladen|entladen|voll|ladestand|stromfresser|leistung|vorhersage|prognose)\b")
PERIOD = (r"(?P<name>vorgestern|gestern|heute|morgen|(?:in )?(?P<which>diese[rnms]?|letzte[rnms]?|vergangene[rnms]?|vorige[rnms]?|vorletzte[rnms]?|laufende[rnms]?) "
          r"(?P<unit>woche|monat|jahr)(?:e?s)?|(?:im )?(?P<month>" + "|".join(MONTHS) + r")(?: (?P<year>\d{4}))?)")
PERIODS = re.compile(rf"\b{PERIOD}\b")
# Everything else that belongs to such a question. Any other word has to be the name of a device.
FILL = frozenset("wie viel viele wieviel hoch ist war sind waren wird werden was wer welche welches welcher welchen haben hat hatten hatte habe ich "
                 "wir uns unser unsere unseren unserer unserem der die das den dem des ein eine einen im in am an auf für von vom aus zu zum und "
                 "es ihr mir man so denn eigentlich bisher schon insgesamt haus zuhause hause daheim als mehr weniger gibt gab kommt noch "
                 "sag sage nenne zeig gegenüber vergleich verglichen mit bei beim gerät geräte teuer energiedashboard laut netz anlage "
                 "rein raus lädt entlädt hoch sein davon eigenen eigene durch am meisten grösste grössten grösster wert stand".split())


@dataclass(frozen=True)
class Span:
    """Period in whole days; "named" is how it is called in an answer."""
    first: date
    after: date                  # first day that does not belong to it any more
    named: str
    unit: str = "day"

    def running(self, today: date) -> bool:
        return self.first <= today < self.after


@dataclass(frozen=True)
class Question:
    topic: str
    kind: str = AMOUNT
    span: Span | None = None
    against: Span | None = None  # period to compare with
    device: str = ""             # words that can only be the name of a device
    follows: bool = False        # "Ist das mehr als gestern?" goes on with the question before


def day(first: date, named: str) -> Span:
    return Span(first, first + timedelta(days=1), named)


def next_month(first: date) -> date:
    return (first.replace(day=28) + timedelta(days=4)).replace(day=1)


def month(first: date, named: str) -> Span:
    return Span(first, next_month(first), named, "month")


def named_span(match: re.Match, today: date) -> Span:
    """Period of a match of PERIOD."""
    name, unit = match["name"], match["unit"]
    if name in ("heute", "gestern", "vorgestern", "morgen"):
        return day(today - timedelta(days={"heute": 0, "gestern": 1, "vorgestern": 2, "morgen": -1}[name]), name)
    if match["month"]:
        number = MONTHS.index(match["month"]) + 1
        year = int(match["year"]) if match["year"] else today.year - (number > today.month)
        return month(date(year, number, 1), f"im {match['month'].capitalize()}{f' {year}' if match['year'] else ''}")
    which = match["which"]
    back = 0 if which.startswith(("diese", "laufende")) else 2 if which.startswith("vorletzte") else 1
    called = ("diese", "letzte", "vorletzte")[back]
    if unit == "woche":
        monday = today - timedelta(days=today.weekday() + 7 * back)
        return Span(monday, monday + timedelta(days=7), f"{called} Woche", "week")
    if unit == "monat":
        first = today.replace(day=1)
        for _ in range(back):
            first = (first - timedelta(days=1)).replace(day=1)
        return month(first, f"{called}n Monat")
    first = date(today.year - back, 1, 1)
    return Span(first, date(first.year + 1, 1, 1), f"{called}s Jahr", "year")


def before(span: Span, today: date) -> Span:
    """The period before, for "mehr als sonst"."""
    first = span.first - timedelta(days=1)
    if span.unit == "month":
        return month(first.replace(day=1), "im Monat davor")
    if span.unit == "year":
        return Span(date(first.year, 1, 1), span.first, "im Jahr davor", "year")
    length = span.after - span.first
    return Span(span.first - length, span.first, "am Tag davor" if length.days == 1 else "in der Woche davor" if span.unit == "week"
                else "im gleich langen Zeitraum davor", span.unit)


def energy_question(text: str, today: date) -> Question | None:
    """None if the sentence is about something else, or if only the language model can understand it."""
    sentence = words(text).replace("-", " ")
    if not is_question(text) and not USE.search(sentence):
        return None
    spans = [named_span(match, today) for match in PERIODS.finditer(sentence)][:2]
    if len(spans) == 2 and not MORE.search(sentence):
        return None                 # for example "heute morgen" or "von Januar bis März"
    rest = PERIODS.sub(" ", sentence)
    topic = next((topic for topic, pattern in TOPIC if pattern.search(rest)), ELECTRICITY if TOPS.search(rest) and USE.search(rest) else None)
    compares = bool(MORE.search(rest))
    if topic is None or not USE.search(rest):
        left = [word for word in rest.split() if word not in FILL]
        if compares and spans and not left:
            return Question(topic or ELECTRICITY, span=None, against=spans[-1], follows=True)
        if topic is None:
            return None
    if not (USE.search(rest) or COSTS.search(rest) or TOPS.search(rest)):
        return None
    if "kostet" in rest.split() and not spans:
        return None                 # the price is asked, not what was paid
    present = PRESENT.search(text.casefold()) and not spans
    kind = TOP if TOPS.search(rest) else COST if COSTS.search(rest) else NOW if present else AMOUNT
    for pattern in (*(pattern for _, pattern in TOPIC), COSTS, TOPS, PRESENT, USE):
        rest = pattern.sub(" ", rest)
    device = " ".join(word for word in rest.split() if word not in FILL)
    question = Question(topic, kind, spans[0] if spans else None, device=device)
    if compares:
        if len(spans) == 2:
            return replace(question, against=spans[1])
        if spans and spans[0].first < today and not spans[0].running(today):
            # "Mehr als letzte Woche" compares with the present week.
            present = {"day": day(today, "heute"), "month": month(today.replace(day=1), "diesen Monat"),
                       "week": Span(today - timedelta(days=today.weekday()), today + timedelta(days=7 - today.weekday()), "diese Woche", "week"),
                       "year": Span(date(today.year, 1, 1), date(today.year + 1, 1, 1), "dieses Jahr", "year")}[spans[0].unit]
            return replace(question, span=present, against=spans[0])
        return replace(question, against=before(question.span or day(today, "heute"), today))
    return question
