"""Fixed German questions to the DODENA integrations that need no language model."""
import re

from ..sentences import words
from .katharch import ALL_ROOMS

EVERYWHERE = {"alles", "alle räume", "alle zimmer", "überall", "das ganze haus", "ganze haus", "die ganze wohnung"}
THE = r"(?:(?:in der|in dem|in den|im|in|der|die|das|den|dem) )?"
LAST = r"(?: (?:zuletzt|zum letzten mal|das letzte mal))?"
STILL = r"(?: (?:denn|noch|eigentlich))*"
CLEAN = (
    (re.compile(rf"(?:reinige?|putze?) {THE}(?P<room>.+)"), None),
    (re.compile(rf"mache? {THE}(?P<room>.+) sauber"), None),
    (re.compile(rf"(?:sauge?|staubsauge?) {THE}(?P<room>.+)"), "saugen"),
    (re.compile(rf"wische? {THE}(?P<room>.+)"), "wischen"),
)
CLEANED = re.compile(rf"wann wurde{LAST} {THE}(?P<room>.+?){LAST} (?P<task>gereinigt|geputzt|gesaugt|gewischt)")
STOCK = tuple(re.compile(pattern) for pattern in (
    rf"wie ?viele? (?P<name>.+?) (?:ist|sind){STILL} (?:da|übrig|vorrätig|auf lager|vorhanden|im haus)",
    rf"wie ?viele? (?P<name>.+?) (?:haben wir|gibt es){STILL}(?: (?:da|übrig|vorrätig|auf lager|im haus))?",
    rf"haben wir{STILL} (?P<name>.+?)(?: (?:da|übrig|vorrätig|auf lager|im haus))?",
))
STUDY = re.compile(r"was (?:muss|soll) (?P<child>\S+(?: \S+)??)(?: heute)?(?: noch)? lernen")
VOCABULARY = tuple(re.compile(pattern) for pattern in (
    r"wie ?viele? vokabeln sind(?: heute| noch)*(?: (?:bei|für) (?P<child>\S+))?(?: heute| noch)* fällig",
    r"wie ?viele? vokabeln (?:hat|habe) (?P<child>\S+)(?: heute| noch)* fällig",
))
HOT_WATER = tuple(re.compile(pattern) for pattern in (
    rf"(?:ist|haben wir|gibt es){STILL} genug warm(?:es ?)?wasser(?: da| zum duschen)?",
    rf"wie ?viel warm(?:es ?)?wasser (?:ist|haben wir|gibt es){STILL}(?: da| übrig)?",
    r"wie (?:warm|heiß) ist das warmwasser", r"reicht das warm(?:e )?wasser(?: noch)?(?: zum duschen| für eine dusche)?",
))
NEW_DEVICES = re.compile(r"(?:gibt es|sind|haben wir)(?: heute| gerade)?(?: ein)? neue[sn]? geräte?(?: heute)? (?:im|in unserem) "
                         r"(?:wlan|netz|netzwerk)")
SLEEP = re.compile(r"wie (?:habe?|hab) ich(?: heute(?: nacht)?| letzte nacht)?(?: denn)? geschlafen|"
                   r"wie war (?:mein schlaf|meine nacht)")
OWN_VALUES = (
    (re.compile(r"wie ?viele? schritte (?:habe?|bin) ich(?: heute)?(?: schon)?(?: gemacht| gegangen| gelaufen)?"),
     ("sensor.total_steps",)),
    (re.compile(r"(?:wie|was) ist meine body ?battery"),
     ("sensor.fitness_body_battery_persoenlich", "sensor.body_battery_most_recent")),
    (re.compile(r"(?:was|wie ?viel) wiege ich"), ("input_number.tanita_gewicht",)),
    (re.compile(r"wie (?:hoch )?ist mein ruhepuls"), ("sensor.resting_heart_rate",)),
)
# "Wie viel Uhr haben wir?" is no question about the stock.
NO_ARTICLE = {"uhr", "grad", "zeit", "geld", "tage", "wochen", "monate", "stunden", "minuten", "prozent", "personen", "strom"}
YES = {"ja", "ja gerne", "ja buchen", "ja buche das", "buchen", "buche das", "jawohl", "genau", "ok", "okay", "ja mach das",
       "mach das", "ja genau"}

NO = {"nein", "nein danke", "nein nicht buchen", "nicht buchen", "abbrechen", "stopp", "stop"}


def confirmed(text: str) -> bool:
    """Only a clear yes confirms a booking."""
    return words(text) in YES


def declined(text: str) -> bool:
    return words(text) in NO


def command(text: str) -> tuple | None:
    """Integration, method and arguments of a fixed sentence."""
    sentence = words(text)
    if match := CLEANED.fullmatch(sentence):
        return "katharch", "cleaned", match["room"], {"gesaugt": "saugen", "gewischt": "wischen"}.get(match["task"])
    for pattern, mode in CLEAN:
        if match := pattern.fullmatch(sentence):
            everywhere = sentence.partition(" ")[2] in EVERYWHERE or match["room"] in EVERYWHERE
            return "katharch", "clean", ALL_ROOMS if everywhere else match["room"], mode
    if any(pattern.fullmatch(sentence) for pattern in HOT_WATER):
        return "hot_water", "enough"
    if match := STUDY.fullmatch(sentence):
        return "mathemarch", "study", match["child"]
    for pattern in VOCABULARY:
        if match := pattern.fullmatch(sentence):
            return "phase6", "due", match["child"]
    if NEW_DEVICES.fullmatch(sentence):
        return "network", "new_devices"
    if SLEEP.fullmatch(sentence):
        return "soma", "sleep"
    for pattern, keys in OWN_VALUES:
        if pattern.fullmatch(sentence):
            return "soma", "value", *keys
    for pattern in STOCK:
        if (match := pattern.fullmatch(sentence)) and match["name"] not in NO_ARTICLE:
            return "stock", "stock", match["name"]
    return None
