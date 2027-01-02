"""Fixed German sentences that need no language model."""
from difflib import SequenceMatcher
import re

from .number_words import digits

FILLERS = {"akudiko", "bitte", "computer", "doch", "hier", "jetzt", "mal"}
VERB = r"(?:(?:mache?|schalte?) )?"
NUMBERS = {"1": 1, "eins": 1, "2": 2, "zwei": 2, "3": 3, "drei": 3}
LIGHT = r"(?:(?:das|die|alle) )?(?:licht|lichter|lampen|beleuchtung)"
# Any sentence about light, also one that only the language model understands.
LIGHT_TOPIC = re.compile(r"licht|lampe|leucht|\bhell(?:er)?\b|\bdunk(?:el|ler)\b")
STATE = r"(?P<state>an|ein|aus)(?: ?(?:machen|schalten))?"
IN = r"(?:im|in der|in dem|in den|in(?! de[rmn] ))"
SENTENCES = tuple(re.compile(pattern) for pattern in (
    rf"{VERB}{LIGHT}(?: {IN} (?P<room>.+))? {STATE}",       # Licht (in der Küche) aus
    rf"{VERB}{LIGHT} {STATE} {IN} (?P<room>.+)",            # Licht aus in der Küche
    rf"{VERB}{IN} (?P<room>.+?) {LIGHT} {STATE}",            # in der Küche das Licht aus
    rf"{VERB}(?:das )?(?P<room>\S+?) ?licht {STATE}",       # Küchenlicht aus, Küche Licht aus
))


ALARM = r"(?:(?:den|meinen|einen) )?wecker(?: (?:nummer )?(?P<slot>1|2|3|eins|zwei|drei))?"
TIME = r"(?P<hour>\d{1,2})(?:[:.](?P<minute>\d{2})(?: uhr)?| uhr(?: (?P<minute_after>\d{1,2}))?)"
ALARM_SET = tuple(re.compile(pattern) for pattern in (
    rf"(?:(?:stelle?|setze?) )?{ALARM} (?:auf|um) {TIME}(?: (?:ein|stellen|einstellen))?",
    rf"wecke? mich um {TIME}",
))
ALARM_SWITCH = re.compile(rf"(?:(?:mache?|schalte?|stelle?) )?{ALARM} "
                          r"(?P<state>an|ein|aus|ab)(?: ?(?:machen|schalten|stellen))?")


RED = r"(?:(?:den|einen) )?(?:rote[rn]? ?alarm|alarm(?:stufe)? rot)"
RED_ALERT = tuple(re.compile(pattern) for pattern in (
    rf"{RED}(?: (?:an|auslösen|aktivieren|starten|einschalten|anschalten))?",   # roter Alarm (an)
    rf"löse {RED} aus", rf"(?:aktiviere|starte) {RED}", rf"schalte {RED} (?:an|ein)",
))
ANY_ALERT = r"(?:(?:den|der) )?(?:rote[rn]? ?)?alarm(?:stufe)?(?: rot)?"
END_ALERT = tuple(re.compile(pattern) for pattern in (
    rf"{ANY_ALERT} (?:aus|beenden|ausschalten|abschalten|stoppen|stopp|aufheben|deaktivieren)",  # Alarm beenden
    rf"(?:beende|stoppe?|deaktiviere) {ANY_ALERT}", rf"(?:schalte|mache?) {ANY_ALERT} aus", rf"hebe {ANY_ALERT} auf",
    r"entwarnung",
))


# "Roter Alarm" as short sentence; what sounds alike leads to a question, never to an alarm.
ALIKE = 0.7
# Answers to an alarm clock that is ringing.
SNOOZE = re.compile(r"(?:den )?(?:wecker )?(?:schlummern|snooze|später|weiterschlafen)|(?:ich will )?weiterschlafen|"
                    r"(?:noch |in )?(?:5|fünf|ein paar) minuten(?: (?:noch|später|schlummern|weiterschlafen))?")
STOP = re.compile(r"(?:(?:den )?(?:wecker|alarm) )?(?:aus|ab|stopp?|beenden|ausmachen|ausschalten|abstellen|ruhe|genug)|"
                  r"(?:mache?|schalte?|stelle?) (?:den )?(?:wecker|alarm) (?:aus|ab)|(?:beende|stoppe?) (?:den )?(?:wecker|alarm)|"
                  r"(?:ich bin )?(?:schon )?wach|ich stehe auf|okay|ja")


def words(text: str) -> str:
    """Sentence in lower case without punctuation and filler words; times stay complete."""
    found = re.findall(r"\d{1,2}[:.]\d{2}(?!\d)|[\w-]+", text.casefold())
    return " ".join(word for word in found if word not in FILLERS)


CALL = tuple(re.compile(pattern) for pattern in (
    r"(?:rufe?) (?:(?:in der|in dem|im|den|die|das) )?(?P<name>.+) an",   # rufe Lukas an
    r"(?:(?:in der|in dem|im) )?(?P<name>.+) anrufen",                    # Lukas anrufen
))


# Beginning of a question; "Kannst du ..." is a request, and so is "Sag mir Bescheid, wenn ...".
QUESTION = re.compile(r"(?:(?:und|aber|sag|denn) )?(?:wer|wen|wem|wessen|was|wann|wo|wohin|woher|wie|"
                      r"wie ?viele?|welche[mnrs]?|warum|wieso|weshalb|womit|seit wann|ob|ist|sind|war|waren|bin|bist|seid|wird|werden|wurden?|hat|habe?|habt|hast|haben|hatte|hatten|"
                      r"gibt|gab|läuft|laufen|lief|liefen|steht|stehen|stand|liegt|geht|kommt|kam|regnet|schneit|brennt|brauche?|brauchen|muss|müssen|"
                      r"soll|sollen|sollte|darf|dürfen|(?:aktuell|momentan|derzeitig)e[nrs]?|"
                      r"(?:kannst du |könntest du )?(?:mir |uns )?(?:sage?|sagen|sagst du|verrate?|nenne?|erzähle?|lies|weisst du)"
                      r"(?! (?:mir |uns )?bescheid)(?: (?:mir|uns))?)\b")
REQUEST = re.compile(r"(?:kannst|könntest|würdest|machst|schaltest|stellst|tust) (?:du|sie)\b")


# "Dann wird der Hausmüll abgeholt": nobody tells this to AKUDIKO, the question began with "Wann".
MISHEARD_WHEN = re.compile(r"\A\s*(?:dann|man(?= (?:war|ist|wurde)\b))(?=\s+(?:wird|werden|wurden?|ist|sind|war|waren|kommt|kommen|hat|habe|haben|hatten?|beginnt|beginnen|"
                           r"endet|enden|startet|fährt)\b)", re.IGNORECASE)
# "Die habe ich heute geschlafen?", "So ist der Ladestand?"
MISHEARD_HOW = re.compile(r"\A\s*(?:die(?=\s+(?:viele?\b|lange\b|hab(?:e|en)?\s+(?:ich|wir)\b.*\bgeschlafen))|"
                          r"so(?=\s+(?:ist|sind)\s+(?:der|die)\b.*\?))", re.IGNORECASE)
# "Macht das Licht an?", "Krufe Anna an", "Ich erinnere mich morgen um 10 Uhr an ..."
MISHEARD_ORDER = re.compile(r"\A\s*(mach|schalt|stell|dreh)e?t(?=\s.*\b(?:an|aus|auf|zu|ein|ab|hoch|runter|heller|dunkler|lauter|leiser|wärmer|"
                            r"kälter|prozent|grad)\W*\Z)", re.IGNORECASE)
MISHEARD_CALL = re.compile(r"\A\s*krufe?(?=\s)", re.IGNORECASE)
MISHEARD_REMIND = re.compile(r"\A\s*ich erinnere mich(?=\s.*(?:\b(?:um|in) \d|\b(?:morgen|übermorgen|heute abend)\b))", re.IGNORECASE)
# The wake word that was recorded with the sentence: "Herr Akutico, 30 Prozent lauter"
MISHEARD_WAKE_WORD = re.compile(r"\A\s*(?:hey|hei|he|herr|hallo)[,.!]?\s+a[ck]{1,2}u ?[dt]i[ck]{1,2}o\b[,.!]*\s+(?=\w)", re.IGNORECASE)
LONGEST = 400      # letters of a sentence that is worth it
CORRECTIONS = ((MISHEARD_WAKE_WORD, ""), (MISHEARD_WHEN, "Wann"), (MISHEARD_HOW, "Wie"), (MISHEARD_CALL, "Rufe"), (MISHEARD_REMIND, "Erinnere mich"),
               (MISHEARD_ORDER, lambda match: f"{match[1].capitalize()}{'e' if match[1].casefold() != 'mach' else ''}"))
# There is no such machine in the house; the dishwasher is meant.
MISHEARD_DISHWASHER = re.compile(r"\b(s)piel(?=[- ]?maschine)", re.IGNORECASE)
# What somebody wants to see -> page of the display, see SCREENS in const.py
PAGES = {"uhr": "Uhr", "uhrzeit": "Uhr", "raumklima": "Raumklima", "temperatur": "Raumklima", "wecker": "Wecker", "ortung": "Ortung",
         "wetter": "Wetter", "warnungen": "Warnungen", "mathemarch": "Mathemarch", "kalender": "Kalender", "kamera": "Kamera",
         "radio": "Radio", "katharch": "Katharch", "reinigung": "Katharch", "saugroboter": "Katharch", "warmwasser": "Warmwasser",
         "stratotherm": "Warmwasser", "vorrat": "Vorrat", "waage": "Zigaria", "zigaria": "Zigaria", "waschmittelwaage": "Zigaria",
         "soma": "Soma", "gesundheit": "Soma", "zyxel": "Zyxel", "netzwerk": "Zyxel", "wlan": "Zyxel", "anker": "Anker", "mikrofontest": "Mikrofontest", "einstellungen": "Über", "version": "Über"}
SHOW_PAGE = re.compile(r"(?:kannst du |könntest du )?(?:zeige?|zeigen|öffne) (?:(?:mir|uns) )?(?:(?:die|den|das) )?"
                       rf"(?:(?:seite|ansicht) )?(?P<page>{'|'.join(PAGES)})(?: (?:an|zeigen|anzeigen|öffnen))?")
# "Zeige mir." without the thing to be shown
SHOW_WHAT = re.compile(r"(?:kannst du |könntest du )?(?:zeige?|zeigen)(?: (?:mir|uns))?(?: (?:die|den|das|der|eine?n?|was|etwas))?(?: an)?|"
                       r"(?:kannst|könntest) du (?:mir |uns )?(?:was |etwas )?(?:zeigen|anzeigen)")


def well_heard(text: str) -> str:
    """The sentence with what the speech recognition typically mishears put right, and with numbers as digits."""
    if len(text) > LONGEST:
        return text
    text = digits(text)
    for pattern, right in CORRECTIONS:
        text = pattern.sub(right, text, count=1)
    return MISHEARD_DISHWASHER.sub(r"\1pül", text)


# The end of a sentence, but not "6. Januar" or "z. B."
SENTENCE_END = re.compile(r"(?<![\s.]\w)(?<!\d)[.!?](?=\s+\S)|\?(?=\s+\S)")
# What follows is a request of its own and no chatter in the background.
GOES_ON = re.compile(r"(?:und|oder|dann|danach|ausserdem|bitte|nein|ne|nee|ich meine?|quatsch|doch|sonst|"
                     r"(?:mach|schalt|stell|dreh|fahr|öffne|schlie(?:ß|ss)|spiel|ruf|erinner|zeig|sag|lies|les|setz|trag|nenn|starte?|stopp|dimm)\w*)\b")
REMIND = re.compile(r"erinner", re.IGNORECASE)
# What is told to somebody else may have several sentences.
DICTATED = re.compile(r"(?:sag|frag|richte|nenn|bestell|schreib|trag|setz)\w*\b")


def first_sentence(text: str) -> str | None:
    """The first sentence if only chatter follows it, for example what other people in the room were saying."""
    if len(text) > LONGEST or (end := SENTENCE_END.search(text)) is None:
        return None
    first, rest = text[:end.end()].strip(), text[end.end():].strip()
    follows = words(rest)
    if len(words(first).split()) < 2 or DICTATED.match(words(first)) or GOES_ON.match(follows) or rest.endswith("?") and is_question(rest):
        return None
    if REMIND.match(first) and re.search(r"\d", rest):
        return None                       # "Erinnere mich heute Abend an die Pizza. 18 Uhr."
    return first


def only_question(text: str) -> str:
    """A complete question without the chatter after it; any other text stays as it is."""
    first = first_sentence(text)
    return first if first and first.endswith("?") and is_question(first) else text


CALLED = "heyakudiko"


def only_called(text: str) -> bool:
    """Whether nothing but the wake word was said, also if it was misheard, for example "Hey, Erku Dico"."""
    letters = "".join(re.findall(r"\w+", text.casefold()))
    return letters in ("hey", "akudiko") or len(text) <= 2 * len(CALLED) and SequenceMatcher(None, letters, CALLED).ratio() >= 0.75

def shows_nothing(text: str) -> bool:
    """Whether somebody wants to see something without saying what."""
    return SHOW_WHAT.fullmatch(words(text)) is not None


def page_command(text: str) -> str | None:
    """Page of the display that somebody wants to see."""
    match = SHOW_PAGE.fullmatch(words(text))
    return PAGES[match["page"]] if match else None


def is_question(text: str) -> bool:
    sentence = words(text)
    if QUESTION.match(sentence):
        return True
    # The speech recognition sets a question mark according to the intonation.
    return text.rstrip().endswith("?") and not REQUEST.match(sentence)


def alert_command(text: str) -> bool | None:
    """True starts the red alert, False ends an alert. The alarm clock is always called "Wecker"."""
    sentence = words(text)
    if any(pattern.fullmatch(sentence) for pattern in END_ALERT):
        return False
    return True if any(pattern.fullmatch(sentence) for pattern in RED_ALERT) else None


def nearly_red_alert(text: str) -> bool:
    """A misheard "Roter Alarm", for example "Roter Lauch"."""
    sentence = words(text)
    return (len(sentence.split()) == 2 and not LIGHT_TOPIC.search(sentence) and alert_command(text) is None
            and "wecker" not in sentence and SequenceMatcher(None, sentence, "roter alarm").ratio() >= ALIKE)


def ringing_command(text: str) -> str | None:
    """"stop" or "snooze" as an answer to a ringing alarm clock."""
    sentence = words(text)
    return "snooze" if SNOOZE.fullmatch(sentence) else "stop" if STOP.fullmatch(sentence) else None


def call_command(text: str) -> str | None:
    """Person or room that shall be called."""
    sentence = words(text)
    for pattern in CALL:
        if match := pattern.fullmatch(sentence):
            return match["name"]
    return None


def alarm_command(text: str) -> tuple[int | None, str, int | None] | None:
    """Number of the alarm if named, operation "set", "on" or "off" and minute of the day."""
    sentence = words(text)
    for pattern in ALARM_SET:
        if match := pattern.fullmatch(sentence):
            hour, minute = int(match["hour"]), int(match["minute"] or match["minute_after"] or 0)
            if hour > 23 or minute > 59:
                return None
            return NUMBERS.get(match.groupdict().get("slot")), "set", hour * 60 + minute
    if match := ALARM_SWITCH.fullmatch(sentence):
        return NUMBERS.get(match["slot"]), "on" if match["state"] in {"an", "ein"} else "off", None
    return None


def light_command(text: str) -> tuple[str, list[str]] | None:
    """Operation and possible names of the room; no name means the room of the pod.

    The names are only candidates. A sentence that merely looks similar yields a
    name that no room has, and is left to the language model.
    """
    sentence, rooms, operation = words(text), [], None
    for pattern in SENTENCES:
        if match := pattern.fullmatch(sentence):
            operation = "turn_off" if match["state"] == "aus" else "turn_on"
            room = match.groupdict().get("room")
            if room is None:
                return operation, []
            # "Küchenlicht" and "Dielenlicht" contain a joining n.
            rooms += [room, room.removesuffix("n")]
    return (operation, list(dict.fromkeys(rooms))) if operation else None
