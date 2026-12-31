"""Questions about AKUDIKO itself: what its name means, who has made it, what DODENA is, and which version is installed.

A language model would only guess, so the answers are fixed.
"""
import re

from .places import plain
from .sentences import words

MEANING = ("Akudiko ist ein Kunstwort aus dem Griechischen und bedeutet hören und zeigen. "
           "Ich höre dir zu, zeige dir, was du wissen willst, und steuere das Haus.")
MAKER = "Ich wurde von Gottfried Blumensath erschaffen, bei der Firma DODENA."
COMPANY = "DODENA ist die Firma, die mich entwickelt hat."

# Also as the speech recognition writes them
NAME = r"(?:(?:der|das|ein|dieser) )?a[ck]{1,2}u ?[dt]i[ck]{1,2}o"
FIRM = r"(?:(?:die|der) )?(?:firma )?[dt]o ?[dt]en+a"
MADE = r"(?:erschaffen|geschaffen|gemacht|gebaut|entwickelt|programmiert|erfunden|hergestellt|konstruiert|gebastelt)"
END = r"(?: (?:eigentlich|denn|überhaupt|genau|auf deutsch))*(?: (?:und )?was ist das)?"
QUESTIONS = tuple((re.compile(pattern + END), answer) for pattern, answer in (
    (rf"was (?:bedeutet|heisst|ist)(?: eigentlich| denn)* (?:der name |das wort )?{NAME}", MEANING),
    (r"was (?:bedeutet|heisst)(?: eigentlich| denn)* dein name", MEANING),
    (rf"(?:woher (?:kommt|stammt)|wofür steht)(?: eigentlich| denn)* (?:der name {NAME}|dein name|{NAME})", MEANING),
    (rf"wer hat (?:dich|{NAME})(?: eigentlich| denn)* {MADE}", MAKER),
    (rf"von wem (?:bist du|wurdest du|stammst du|ist {NAME}|wurde {NAME})(?: eigentlich| denn)*(?: {MADE})?", MAKER),
    (r"wer (?:ist|war)(?: eigentlich| denn)* dein (?:erfinder|schöpfer|erschaffer|entwickler|erbauer|hersteller|programmierer|vater)", MAKER),
    (rf"wer steckt hinter (?:dir|{NAME})", MAKER),
    (rf"(?:was|wer) (?:ist|macht|bedeutet|heisst)(?: eigentlich| denn)* {FIRM}", COMPANY),
))


VERSION = {"version", "versionsnummer", "firmware", "firmwareversion", "firmwarestand", "software", "softwareversion", "softwarestand"}
# What else may be in the question; "Welche Version hat Home Assistant?" is about something else.
YOURS = {"deine", "dein", "deiner", "dir", "du"}
VERSION_WORDS = VERSION | YOURS | set(
    "welche welcher welchen welches was für eine wie die der das auf in mit bei von diesem dieses gerät ist sind lautet läuft läufst "
    "hast hat habt bist haben wir gerade aktuell aktuelle jetzt momentan denn eigentlich installiert installierte drauf "
    "aufgespielt".split())


def asks_for_version(text: str) -> bool:
    """Whether somebody asks which version of AKUDIKO is installed."""
    said = words(text).split()
    if not said or not VERSION & set(said) or not set(said) <= VERSION_WORDS:
        return False
    return any(word.startswith("welche") for word in said) or said[0] in ("was", "wie") and bool(YOURS & set(said))


def installed_versions(firmware: str | None, integration: str) -> str:
    """"firmware" is empty if the device has not reported it."""
    if not firmware:
        return f"In Home Assistant ist die Integration {integration} installiert. Die Version der Firmware kenne ich gerade nicht."
    if firmware == integration:
        return f"Installiert ist Version {firmware}, auf diesem AKUDIKO und in Home Assistant."
    return f"Auf diesem AKUDIKO ist die Firmware {firmware} installiert, in Home Assistant die Integration {integration}."


def about_itself(text: str) -> str | None:
    """Answer to a question about AKUDIKO; None if the sentence is about something else."""
    sentence = re.sub(r"^(?:hey |okay )?akudiko (?=w|von)", "", plain(text).replace("-", " "))
    return next((answer for pattern, answer in QUESTIONS if pattern.fullmatch(sentence)), None)
