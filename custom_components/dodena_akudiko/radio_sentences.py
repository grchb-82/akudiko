"""Fixed German sentences about the radio, and which station a spoken name means."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import re

from .own_volume import BY, STEP_PERCENT, volume_command
from .places import most_alike
from .sentences import words

NUMBERS = {word: str(number) for number, word in enumerate(("null", "eins", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun"))}
TENS = {word: str(number) for number, word in zip(range(10, 101, 5), (
    "zehn", "fünfzehn", "zwanzig", "fünfundzwanzig", "dreissig", "fünfunddreissig", "vierzig", "fünfundvierzig", "fünfzig", "fünfundfünfzig",
    "sechzig", "fünfundsechzig", "siebzig", "fünfundsiebzig", "achtzig", "fünfundachtzig", "neunzig", "fünfundneunzig", "hundert"))}
RADIO = r"(?:(?:das|dein) )?(?:web|internet)?radio"
SWITCH = r"(?:(?:mache?|schalte?|stelle?|drehe?) )?"
DONE = r"(?: ?(?:machen|schalten|stellen))?"
STATION = r"(?:(?:den|der|einen|zum|zu|auf) )*(?:radio)?sender"
# "Stühle" is what the speech recognition makes of "Spiele" or "Stelle".
PLAY = r"(?:ich )?(?:spiele?|starte?|stelle?|stühle)"
# Operation -> sentences; the first match counts.
ORDERS = {
    "stop": (rf"{SWITCH}{RADIO} (?:aus|ab){DONE}", rf"(?:stoppe?|beende|stopp) {RADIO}", rf"{RADIO} (?:stopp?|stoppen|beenden)"),
    "play": (rf"{SWITCH}{RADIO} (?:an|ein){DONE}", rf"{PLAY} ?{RADIO}(?: ab)?", rf"{RADIO}(?: starten| hören| spielen)?",
             rf"ich (?:will|möchte|würde gerne?) {RADIO} hören"),
    "next": (rf"(?:{SWITCH}|spiele? |nimm )(?:(?:den|einen|auf den|zum) )?(?:nächste[nrs]?|andere[nrs]?) (?:radio)?sender(?: an| ein)?",
             rf"{STATION} (?:weiter|vor)(?: schalten)?", r"(?:radio )?weiterschalten"),
    "previous": (rf"(?:{SWITCH}|spiele? |nimm )(?:(?:den|auf den|zum) )?(?:vorige[nrs]?|vorherige[nrs]?|letzte[nrs]?) (?:radio)?sender(?: an| ein)?",
                 rf"{STATION} zurück(?: schalten)?"),
    "playing": (r"(?:welcher|was für ein|welches) (?:(?:radio)?sender|radio)(?: (?:läuft|ist|spielt|höre ich))?(?: (?:das|gerade|da|hier|denn|an|eingestellt))*",
                r"was läuft (?:(?:gerade|da|hier|denn) )*(?:im radio)", r"was läuft im radio(?: gerade)?"),
    "stations": (r"(?:welche|was für) (?:radio)?sender (?:gibt es|hast du|kennst du|kannst du(?: spielen)?|sind (?:da|dabei|eingestellt)|kann ich hören)",),
}
SENTENCES = {operation: tuple(re.compile(pattern) for pattern in patterns) for operation, patterns in ORDERS.items()}
# Only while the radio of this device is on
ENOUGH = re.compile(r"(?:stopp?|aus|ausmachen|ausschalten|ruhe|(?:mache?|schalte?) (?:es|das|sie|die musik) aus|(?:die )?musik (?:aus|stopp?|ausmachen))")
OWN_VOICE = re.compile(r"\b(?:stimme|sprache|ansagen?|dich|sprich|sprechen|rede|reden|du)\b")
PERCENT = rf"(?P<percent>\d{{1,3}}|{'|'.join(TENS)})(?: prozent)?(?: lautstärke)?"
LEVEL = re.compile(rf"{SWITCH}{RADIO} (?:auf )?{PERCENT}{DONE}")
# "Radio an, 15 Prozent"
ON_AT_LEVEL = tuple(re.compile(pattern) for pattern in (
    rf"{SWITCH}{RADIO} (?:an|ein){DONE} (?:(?:und|mit|auf|bei) )*(?:lautstärke )?(?:auf )?{PERCENT}",
    rf"(?:spiele?|starte?) {RADIO} (?:(?:mit|auf|bei) )?(?:lautstärke )?{PERCENT}"))
LOUDER = re.compile(rf"{SWITCH}{RADIO} (?:(?:etwas|ein bisschen|ein wenig|viel|noch) )*(?P<change>lauter|leiser)(?: (?P=change))*{DONE}")
LOUDER_BY = re.compile(rf"{SWITCH}{RADIO} {BY} (?P<change>lauter|leiser){DONE}")
NAMED = tuple(re.compile(pattern) for pattern in (
    r"(?:ich )?(?:spiele?|starte?|nimm) (?P<name>.+?)(?: ab)?",
    r"(?:schalte?|mache?|stelle?|wechsele?|wechsle) (?:das radio )?(?:auf |zu )?(?P<name>.+?)(?: (?:an|ein|um))?",
    r"(?P<name>.+?) (?:spielen|hören|an|ein|anmachen|einschalten|anschalten)", r"ich (?:will|möchte|würde gerne?) (?P<name>.+?) hören"))
BEFORE = re.compile(r"^(?:(?:mir|uns|den|das|der|die|sender|radiosender|radio) )+")
AFTER = re.compile(r"(?: (?:im radio|ab|an|bitte))+$")


@dataclass(frozen=True)
class RadioOrder:
    operation: str
    names: tuple[str, ...] = ()        # possible names of a station
    whole: str = ""                    # sentence that is perhaps nothing but a name
    value: float | None = None         # percent, also for "play", or the steps to go: 1 louder, -2 quieter


def parts(name: str) -> list[str]:
    """Words of a name; "SWR 3", "SWR3" and "SWR drei" have the same ones."""
    found = re.findall(r"[^\W\d_]+|\d+", name.casefold())
    return [NUMBERS.get(part, part) for part in found]


def key(name: str) -> str:
    return "".join(parts(name))


def radio_order(text: str, on: bool) -> RadioOrder:
    """What the sentence wants. Without a fixed sentence the names are only candidates that have to be looked up."""
    sentence = words(text)
    for operation, patterns in SENTENCES.items():
        if any(pattern.fullmatch(sentence) for pattern in patterns):
            return RadioOrder(operation)
    for operation, patterns in (("set volume", (LEVEL,)), ("play", ON_AT_LEVEL)):
        match = next((found for pattern in patterns if (found := pattern.fullmatch(sentence))), None)
        if match and (percent := int(TENS.get(match["percent"], match["percent"]))) <= 100:
            return RadioOrder(operation, value=percent)
    if match := LOUDER.fullmatch(sentence):
        return RadioOrder("change volume", value=1 if match["change"] == "lauter" else -1)
    if (match := LOUDER_BY.fullmatch(words(text.replace("%", " Prozent")))) and 0 < int(match["by"]) <= 100:
        return RadioOrder("change volume", value=int(match["by"]) / STEP_PERCENT * (1 if match["change"] == "lauter" else -1))
    if on and ENOUGH.fullmatch(sentence):
        return RadioOrder("stop")
    if on and not OWN_VOICE.search(sentence) and (command := volume_command(text)) and command[1] is None:
        return RadioOrder("change volume", value=command[0])
    names = []
    for pattern in NAMED:
        if match := pattern.fullmatch(sentence):
            names.append(AFTER.sub("", BEFORE.sub("", match["name"])))
    return RadioOrder("station", tuple(dict.fromkeys(name for name in names if name)), sentence)


def meant(spoken: str, stations: Iterable[str], exactly: bool = False) -> str | None:
    """Name of the station that was meant: the same, one that begins with it, contains it or sounds alike."""
    names, wanted, pieces = sorted(stations, key=len), key(spoken), parts(spoken)
    if len(wanted) < 2:
        return None
    if same := [name for name in names if key(name) == wanted]:
        return same[0]
    # "SWR1" is "SWR1 Baden-Württemberg", but never "SWR10".
    if begins := [name for name in names if parts(name)[:len(pieces)] == pieces]:
        return begins[0]
    if exactly:
        return None
    if len(wanted) >= 4 and (within := [name for name in names if set(pieces) <= set(parts(name))]):
        return within[0]
    known = {key(name): name for name in names}
    # Another number is another station, however much the names resemble each other.
    digits = re.findall(r"\d+", wanted)
    alike = most_alike(wanted, [name for name in known if re.findall(r"\d+", name) == digits])
    return known[alike] if alike else None
