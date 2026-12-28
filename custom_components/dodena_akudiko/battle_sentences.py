"""Spoken orders of the battle, see battle.py. They count only while it is running, except for the start."""
import re

from .sentences import words

PHASER = r"(?:ph|f|v)a[sz]er(?:bänke|banken|n)?"
TORPEDO = r"(?:(?:photonen|quanten)[ -]?)?tor?pedos?"
FIRE = r"(?:feuern?|los|abfeuern|abschießen|abschiessen|schuss)"
BATTLE = r"(?:(?:ein |eine |das |die |den |der |dem |zum |zur )?(?:gefecht|kampf|zielerfassung|gefechtsstation(?:en)?))"
START = re.compile(rf"{BATTLE}(?: (?:starten|beginnen|aktivieren|öffnen|an))?|(?:starte?|beginne?|aktiviere|öffne) {BATTLE}|"
                   rf"(?:auf|alle mann auf) {BATTLE}|auf in den kampf|ziel erfassen|zeige?(?: mir| uns)? {BATTLE}")
ORDERS = {name: re.compile(pattern) for name, pattern in {
    "phaser": rf"{PHASER}(?: {FIRE})*|(?:feuern?|mit) (?:die |den |mit |mit den )?{PHASER}(?: {FIRE})*|feuer(?: frei)?|schie(?:ß|ss)e?n?",
    "torpedo": rf"(?:die |den |einen )?{TORPEDO}(?: {FIRE})*|feuern? (?:die |den |einen )?{TORPEDO}(?: ab)?",
    "shields up": r"schilde?r? (?:hoch|rauf|an|aktivieren|hochfahren|oben)|(?:fahre? )?(?:die )?schilde hoch(?:fahren)?|aktiviere (?:die )?schilde",
    "shields down": r"schilde?r? (?:runter|herunter|aus|deaktivieren|senken|unten)|(?:senke|deaktiviere) (?:die )?schilde",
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
