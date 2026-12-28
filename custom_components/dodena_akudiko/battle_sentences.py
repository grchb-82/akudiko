"""Spoken orders of the battle, see battle.py. They count only while it is running, except for the start."""
import re

from .battle_rules import AIMED, FEINT, JAMMING, NOTHING, RADIO, REPAIR, SCAN, SHIELDS, WEAPONS
from .sentences import QUESTION, words

PHASER = r"(?:ph|f|v)a[sz]er(?:bänke|banken|n)?"
TORPEDO = r"(?:(?:photonen|quanten)[ -]?)?tor?pedos?"
FIRE = r"(?:feuern?|los|abfeuern|abschießen|abschiessen|schuss)"
BATTLE = r"(?:(?:ein |eine |das |die |den |der |dem |zum |zur )?(?:gefecht|kampf|zielerfassung|gefechtsstation(?:en)?))"
START = re.compile(rf"{BATTLE}(?: (?:starten|beginnen|aktivieren|öffnen|an))?|(?:starte?|beginne?|aktiviere|öffne) {BATTLE}|"
                   rf"(?:auf|alle mann auf) {BATTLE}|auf in den kampf|zeige?(?: mir| uns)? {BATTLE}|"
                   # What the speech recognition makes of "Zielerfassung" and "Auf Gefechtsstation"
                   r"ziel ?(?:der |er|ver|zur )?(?:fassung|erfassung|erfassen|erfasst|verfassung)|"
                   r"(?!.*\balarm)(?:[\w-]+ ){0,2}(?:[\w]+-)?gefechtsstation(?:en)?")
ORDERS = {name: re.compile(pattern) for name, pattern in {
    "phaser": rf"{PHASER}(?: {FIRE})*|(?:feuern?|mit) (?:die |den |mit |mit den )?{PHASER}(?: {FIRE})*|feuer(?: frei)?|schie(?:ß|ss)e?n?",
    "torpedo": rf"(?:die |den |einen )?{TORPEDO}(?: {FIRE})*|feuern? (?:die |den |einen )?{TORPEDO}(?: ab)?",
    "shields up": r"schilde?r? (?:hoch|rauf|an|aktivieren|hochfahren|oben)|(?:fahre? )?(?:die )?schilde hoch(?:fahren)?|aktiviere (?:die )?schilde",
    "shields down": r"schilde?r? (?:runter|herunter|aus|deaktivieren|senken|unten)|(?:senke|deaktiviere) (?:die )?schilde",
    "retune shields": r"(?:neue |eine neue )?schilde?r? ?-?frequenz(?: (?:ändern|wechseln|modulieren|anpassen|neu einstellen))?|"
                      r"(?:ändere|wechs[el]{1,2}e?|moduliere) (?:die )?(?:schilde?r? ?-?frequenz|frequenz der schilde)",
    "higher": r"(?:die )?frequenz (?:etwas |ein bisschen )?(?:höher|rauf|hoch|nach oben|erhöhen)|höhere frequenz|erhöhe (?:die )?frequenz",
    "lower": r"(?:die )?frequenz (?:etwas |ein bisschen )?(?:tiefer|niedriger|runter|herunter|nach unten|senken)|tiefere frequenz|senke (?:die )?frequenz",
    "tune": r"(?:die )?(?:frequenz|frequenzmodulation|zielerfassung)(?: (?:modulieren|anpassen|ändern|einstellen|nachstellen|verbessern|suchen))|"
            r"(?:moduliere|ändere|suche|stelle) (?:die )?frequenz(?: (?:ein|nach))?|frequenzmodulation",
    "scan": r"(?:(?:das |den )?(?:ziel|gegner|schiff) )?(?:ein)?scann?(?:en)?|scanne (?:das |den |ihr )?(?:ziel|gegner|schiff)|schwachstelle suchen",
    "evade": r"ausweichen|ausweichmanöver|weiche? aus|hart (?:back|steuer)bord|(?:neuer )?kurs(?: ändern| wechseln)?|ändere (?:den )?kurs",
    "next": r"(?:(?:die )?nächste mission|weiter|nochmal|noch ?mal|noch einmal|neues gefecht|neue mission|bereit|ja(?: bitte| gerne)?)",
    "leave": r"rückzug|(?:das )?(?:gefecht|spiel|kampf|zielerfassung) (?:beenden|abbrechen|aus|ende|schließen|schliessen)|"
             r"beende (?:das |den |die )?(?:gefecht|spiel|kampf|zielerfassung)|aufhören|genug|stopp?|ende",
    "no": r"nein(?: danke)?",
}.items()}


def starts_battle(text: str) -> bool:
    return START.fullmatch(words(text)) is not None


def battle_order(text: str) -> str | None:
    """Order for a running battle."""
    sentence = words(text)
    return next((name for name, pattern in ORDERS.items() if pattern.fullmatch(sentence)), None)


# Every other sentence about the battle is a free order, as long as it is neither a question nor about the house.
# "foe" is always the pattern for the names of the opponent, see names_of.
ABOUT_BATTLE = re.compile(
    r"\b(?:funk\w*|ergebt|ergeben|ergib|kapitul\w+|energie|waffen\w*|antrieb\w*|triebwerk\w*|schild\w*|torpedo\w*|phaser\w*|gegner\w*|"
    r"feind\w*|schiff\w*|traktorstrahl\w*|warp\w*|impuls\w*|sonde\w*|störsignal\w*|störsender|tarn\w*|manöver|repariert?|reparieren|"
    r"schwachstelle\w*|ablenkung\w*|täusch\w*|ziel|ziele|zielt|zielen|crew|brücke|maschinenraum|enterkommando|frieden|verhandel\w*|"
    r"angriff\w*|angreifen|attacke|euch|eure[mnrs]?)\b")
# Whoever is called "ihr" is the opponent; our own crew is given orders in the singular or without a person.
SPEAKS_TO_THEM = (r"sage? (?:ihnen|denen|ihm|dem gegner)\b|(?!crew\b|mannschaft\b|alle\b).*\b(?:euch|eure[mnrs]?|ergebt|kapituliert|verschwindet|"
                  r"gebt auf|dreht ab|haut ab|ihr (?:\w+ )?(?:sollt|müsst|könnt|dürft|werdet|seid|habt)|(?:sollt|müsst|könnt|dürft|werdet|seid|habt) ihr)\b|"
                  r"(?:an )?(?:die |den |das |der )?(?:gegner\w*|feind\w*|{foe}) (?:soll\w*|muss|müss\w*|darf|dürf\w*)\b")
CALLS_THEM = r"(?:an )?(?:die |den |das |der )?(?:gegner|feinde?|{foe}) (?P<order>.+)"
THEIR_ORDERS = {"shields up", "shields down", "retune shields", "evade", "leave", "no"}      # "Klingonen, Schilde runter!"
# "Ist", "wer" and "wie" are often about the house, so only these questions count without a word of the battle.
ASKS_FOR_REPORT = re.compile(r"wer (?:sind|ist) (?:das|die|sie|der gegner)|wer seid ihr|(?:gegen wen|mit wem) .*|wie hei(?:ß|ss)en (?:die|sie|ihr)|"
                             r"wie steht(?: e)?s|status|(?:schadens|lage)?bericht|lage|wie ist die lage")
ABOUT_HOUSE = re.compile(
    r"\b(?:licht\w*|lampen?|heizung\w*|thermostat\w*|rollos?|rollladen|rollläden|musik|radio|fernseher|timer|wecker|alarm|termine?|kalender|wetter|"
    r"temperatur|strom\w*|verbrauch\w*|gas|wasser|liste|einkauf\w*|erinnere|küche|bad|flur|\w*zimmer|keller|garten|steckdose|staubsauger|"
    r"waschmaschine|trockner|spülmaschine|lautstärke|lauter|leiser|uhr|uhrzeit)\b")
LONGEST_ORDER = 200               # letters
GUESSES = tuple((re.compile(pattern), idea) for pattern, idea in (
    (r"funk|ergebt|ergeben|ergib|kapitul|frieden|verhandel|angebot", RADIO),
    (r"(?:auf|in|für) (?:die |unsere )?(?:waffen|phaser|torpedos)", WEAPONS),
    (r"(?:auf|in|für) (?:die |unsere )?schild", SHIELDS),
    (r"schwachstelle|ziel|antrieb|triebwerk|angriff|angreifen|attacke", AIMED),
    (r"stör|sonde|computer|virus", JAMMING),
    (r"scan", SCAN),
    (r"repar|flick|maschinenraum", REPAIR),
    (r"täusch|ablenk|manöver|warp|impuls|traktor", FEINT),
    (r"schild", SHIELDS),
    (r"waffen|phaser|torpedo|energie", WEAPONS)))


def names_of(people: str, ship: str) -> str:
    """Pattern for the names of the opponent in a sentence of words(); "people" is already one."""
    return rf"(?:{people.casefold()}|\b{re.escape(ship.casefold())}\b)"


def about_battle(sentence: str, foe: str) -> bool:
    return bool(ABOUT_BATTLE.search(sentence) or re.search(foe, sentence)) and not ABOUT_HOUSE.search(sentence)


def free_order(text: str, foe: str) -> bool:
    """Whether a sentence belongs to a running battle although no fixed order fits."""
    sentence = words(text)
    return (len(text) <= LONGEST_ORDER and (about_battle(sentence, foe) or to_them(text, foe) and not ABOUT_HOUSE.search(sentence))
            and (to_them(text, foe) or not QUESTION.match(sentence)))


def to_them(text: str, foe: str) -> bool:
    """Whether the captain speaks to the opponent. That is a radio message; nobody there has to obey."""
    sentence = words(text)
    if QUESTION.match(sentence) and not re.match(r"sage? ", sentence):
        return False
    if re.match(SPEAKS_TO_THEM.replace("{foe}", foe), sentence):
        return True
    called = re.fullmatch(CALLS_THEM.replace("{foe}", foe), sentence)
    return called is not None and battle_order(called["order"]) in THEIR_ORDERS


def asks_for_report(text: str, foe: str) -> bool:
    """Whether a question is about the battle; the language model of the house knows nothing about it."""
    sentence = words(text)
    return bool(ASKS_FOR_REPORT.fullmatch(sentence) or QUESTION.match(sentence) and about_battle(sentence, foe)) and not to_them(text, foe)


def guessed_idea(text: str) -> str:
    """Meaning of a free order without the language model."""
    sentence = words(text)
    return next((idea for pattern, idea in GUESSES if pattern.search(sentence)), NOTHING)
