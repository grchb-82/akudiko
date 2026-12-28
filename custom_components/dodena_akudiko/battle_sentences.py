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
ABOUT_BATTLE = re.compile(
    r"\b(?:funk\w*|ergebt|ergeben|ergib|kapitul\w+|energie|waffen\w*|antrieb\w*|triebwerk\w*|schild\w*|torpedo\w*|phaser\w*|gegner\w*|"
    r"feind\w*|schiff\w*|traktorstrahl\w*|warp\w*|impuls\w*|sonde\w*|störsignal\w*|störsender|tarn\w*|manöver|repariert?|reparieren|"
    r"schwachstelle\w*|ablenkung\w*|täusch\w*|ziel|ziele|zielt|zielen|crew|brücke|maschinenraum|enterkommando|frieden|verhandel\w*)\b")
TO_THEM = re.compile(r"sage? (?:ihnen|denen|ihm|dem gegner)\b")
ABOUT_HOUSE = re.compile(
    r"\b(?:licht\w*|lampen?|heizung\w*|thermostat\w*|rollos?|rollladen|rollläden|musik|radio|fernseher|timer|wecker|alarm|termine?|kalender|wetter|"
    r"temperatur|strom\w*|verbrauch\w*|gas|wasser|liste|einkauf\w*|erinnere|küche|bad|flur|\w*zimmer|keller|garten|steckdose|staubsauger|"
    r"waschmaschine|trockner|spülmaschine|lautstärke|lauter|leiser|uhr|uhrzeit)\b")
LONGEST_ORDER = 200               # letters
GUESSES = tuple((re.compile(pattern), idea) for pattern, idea in (
    (r"funk|ergebt|ergeben|ergib|kapitul|frieden|verhandel|angebot", RADIO),
    (r"(?:auf|in|für) (?:die |unsere )?(?:waffen|phaser|torpedos)", WEAPONS),
    (r"(?:auf|in|für) (?:die |unsere )?schild", SHIELDS),
    (r"schwachstelle|ziel|antrieb|triebwerk", AIMED),
    (r"stör|sonde|computer|virus", JAMMING),
    (r"scan", SCAN),
    (r"repar|flick|maschinenraum", REPAIR),
    (r"täusch|ablenk|manöver|warp|impuls|traktor", FEINT),
    (r"schild", SHIELDS),
    (r"waffen|phaser|torpedo|energie", WEAPONS)))


def free_order(text: str) -> bool:
    """Whether a sentence belongs to a running battle although no fixed order fits."""
    sentence = words(text)
    return (len(text) <= LONGEST_ORDER and ABOUT_BATTLE.search(sentence) is not None
            and (TO_THEM.match(sentence) or not QUESTION.match(sentence)) and not ABOUT_HOUSE.search(sentence))


def guessed_idea(text: str) -> str:
    """Meaning of a free order without the language model."""
    sentence = words(text)
    return next((idea for pattern, idea in GUESSES if pattern.search(sentence)), NOTHING)
