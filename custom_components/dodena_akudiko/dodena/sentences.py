"""Fixed German questions to the DODENA integrations that need no language model."""
import re

from ..sentences import is_question, words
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
CHILD = r"(?P<child>\S+(?: \S+)??)"
NOW = r"(?: heute| noch)*"
TASKS = r"(?:lern|haus|schul)?aufgaben"
LEARNING_PLAN = r"(?:die |den |eine |eine neue |unsere )?lern ?-?plan(?:ung)?"
FOR = rf"(?: (?:für|von) {CHILD})?"
AGAIN = r"(?: (?:neu|noch einmal|nochmal|erneut|sofort|gleich))*"
PLAN = tuple(re.compile(rf"(?:kannst du |könntest du |würdest du )?{pattern}") for pattern in (
    rf"(?:führe?|mache?) {LEARNING_PLAN}{FOR}{AGAIN}(?: (?:durch|aus))?",
    rf"(?:starte?|aktualisiere?|erneuere?|wiederhole?|erstelle?) {LEARNING_PLAN}{FOR}{AGAIN}",
    rf"(?:löse?|stoße?) {LEARNING_PLAN}{FOR}{AGAIN} (?:aus|an)",
    rf"{LEARNING_PLAN}{FOR}{AGAIN} (?:durchführen|ausführen|starten|aktualisieren|erneuern|wiederholen|erstellen|machen)",
))
OPEN_WORK = tuple(re.compile(pattern) for pattern in (
    rf"was ist{NOW} (?:bei|für|von) {CHILD}{NOW} offen",
    rf"was (?:hat|habe) {CHILD}{NOW} (?:offen|zu tun|zu lernen|zu erledigen)",
    rf"was (?:muss|soll) {CHILD}{NOW} (?:machen|tun|erledigen)",
    rf"welche {TASKS} sind{NOW}(?: (?:bei|für|von) {CHILD})?{NOW} offen",
    rf"welche {TASKS} (?:hat|habe) {CHILD}{NOW}(?: offen)?",
    rf"was ist{NOW} (?:zu|zum) lernen(?: offen)?",
))
OPEN_CARDS = tuple(re.compile(pattern) for pattern in (
    rf"(?:welche|wie ?viele?) vokabeln sind{NOW}(?: (?:bei|für|von) {CHILD})?{NOW} (?:offen|fällig)",
    rf"(?:welche|wie ?viele?) vokabeln (?:hat|habe) {CHILD}{NOW} (?:offen|fällig)",
    rf"(?:welche|wie ?viele?) vokabeln (?:muss|soll) {CHILD}{NOW} (?:lernen|wiederholen|üben)",
))
# Every other way to ask for open tasks and vocabulary, e.g. "Gibt es noch offene Lernaufgaben?"
LEARNING_TOPIC = re.compile(r"\b(?:(?P<cards>vokabeln?)|(?:lern|haus|schul)?[ -]?aufgaben?)\b")
STILL_TO_DO = re.compile(r"\b(?:offene?n?|fällige?n?|noch|übrig|heute|aktuellen?|gibt|hat|habe|haben|muss|müssen|soll|sollen|"
                         r"stehen|steht|zu)\b")
OTHER_MATTER = re.compile(r"\b(?:gestern|morgen|übermorgen|\w*woche|\w*wochenende|monat|letzte\w*|wann|warum|wieso|lange|minuten|"
                          r"erledigt|geschafft|fertig|gelernt|gemacht|geübt|wiederholt|heißt|bedeutet|trage?|erinnere?|lösche?)\b")
LIST_THEM = re.compile(r"(?:nenne?|zeige?|sage?|lies|offene)\b")
HOT_WATER = tuple(re.compile(pattern) for pattern in (
    rf"(?:ist|haben wir|gibt es){STILL} genug warm(?:es ?)?wasser(?: da| zum duschen)?",
    rf"wie ?viel warm(?:es ?)?wasser (?:ist|haben wir|gibt es){STILL}(?: da| übrig)?",
    r"wie (?:warm|heiß) ist das warmwasser", r"reicht das warm(?:e )?wasser(?: noch)?(?: zum duschen| für eine dusche)?",
))
# The mode of the hot water heat pump, which AKUDIKO only enters. What the speech recognition writes -> option
HEAT_PUMP = r"(?:das |die |den |der |dem |des )?(?:warmwasser|warme wasser|boiler|stratotherm|wasserspeicher|(?:warmwasser|brauchwasser|wasser) ?wärmepumpe|brauchwasser)s?"
MODES = ((r"(?:p ?1|p eins) (?:und|plus) (?:p ?2|p zwei)|p ?1 p ?2", "P1 + P2"), (r"p ?1|p eins", "P1"), (r"p ?2|p zwei", "P2"),
         (r"green|grün|grien|grin", "GREEN"), (r"auto|automatik|automatisch", "AUTO"), (r"boost|buhst|bust|booster", "BOOST"), (r"aus|off", "AUS"))
MODE = rf"(?:(?:betriebsart|modus|programm|betrieb) )?(?P<mode>{'|'.join(pattern for pattern, _ in MODES)})(?: ?-?(?:modus|betrieb))?"
MODE_IS = tuple(re.compile(pattern) for pattern in (
    rf"{HEAT_PUMP} (?:steht|ist|läuft)(?: (?:nun|schon|gerade|wieder))* (?:auf|im|in) {MODE}",
    rf"(?:ich habe|wir haben) {HEAT_PUMP} auf {MODE} (?:gestellt|umgestellt|gesetzt|geschaltet)"))
SET_MODE = tuple(re.compile(pattern) for pattern in (
    rf"(?:stelle?|setze?|schalte?|mache?|trage?)(?: die betriebsart (?:vom|von|für))? {HEAT_PUMP} (?:auf|in|im) {MODE}(?: (?:um|ein))?",
    rf"(?:stelle?|schalte?|mache?) {HEAT_PUMP} (?P<mode>aus)",
    rf"(?:stelle?|setze?|trage?) (?:für |beim |bei )?{HEAT_PUMP} {MODE} ein",
    rf"(?:betriebsart (?:vom |von |für )?)?{HEAT_PUMP}(?: (?:auf|in))? {MODE}"))
WHICH_MODE = tuple(re.compile(pattern) for pattern in (
    rf"(?:in |auf |mit )?welche[rmns]? (?:betriebsart|modus|programm) (?:hat|ist|steht|läuft)(?: (?:gerade|aktuell|denn))* (?:für |bei |beim )?{HEAT_PUMP}(?: (?:gerade|aktuell))?(?: eingestellt| eingetragen| aktiv)?",
    rf"(?:wie|worauf) (?:ist|steht) {HEAT_PUMP}(?: gerade)?(?: eingestellt| gestellt)?",
    rf"(?:was|welche) ist die betriebsart (?:vom|von|für) {HEAT_PUMP}"))
NEW_DEVICES = re.compile(r"(?:gibt es|sind|haben wir)(?: heute| gerade)?(?: ein)? neue[sn]? geräte?(?: heute)? (?:im|in unserem) "
                         r"(?:wlan|netz|netzwerk)")
SLEEP = re.compile(r"wie (?:gut |lange? |viel )?(?:habe?|hab|hatte) ich(?: heute(?: nacht)?| (?:letzte|diese|die letzte) nacht)?(?: denn)?(?: gut)? geschlafen|"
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
AGREED = r"(?:ja|jo|jep|jap|jawohl|genau|klar|richtig|korrekt|stimmt|passt|ok|okay|gerne|natürlich|auf jeden fall)"
ORDER = r"(?:mache? (?:das|es)|buchen?(?: das| es)?)"
YES = re.compile(rf"{AGREED}(?: (?:{AGREED}|{ORDER}|danke|das ist (?:richtig|gut)|das (?:stimmt|passt)))*|{ORDER}")
NO = {"keinen", "keine", "keiner", "keines", "nein", "nein danke", "nein nicht buchen", "nicht buchen", "abbrechen", "stopp", "stop"}


def confirmed(text: str) -> bool:
    """Only a clear yes confirms a booking."""
    return YES.fullmatch(words(text)) is not None


def declined(text: str) -> bool:
    return words(text) in NO


# "Hat Anna alle Aufgaben abgeschlossen?" and "Hat Anna noch Aufgaben?" want to hear yes or no.
YES_NO = re.compile(r"(?:hat|habe?|haben|ist|sind|bin|muss|müssen|gibt|war|waren)\b")
FINISHED = r"(?:abgeschlossen|erledigt|fertig|geschafft|gemacht|durch)"
ALL_DONE = re.compile(rf"(?:hat|habe?|haben|ist|sind|bin)\b(?=.*\b{FINISHED}\b)(?!.*\b(?:gestern|wann|woche|wochenende)\b)")
CHILD_DONE = re.compile(r"(?:ist|bin) (?P<child>\w+)(?: (?:schon|heute|denn|eigentlich|mit|allem|dem|lernen|für))* fertig(?: für heute)?")


def yes_or_no(sentence: str) -> str | None:
    """What a yes would mean: "done", "open", or None for a question that needs another answer."""
    if ALL_DONE.match(sentence):
        return "done"
    return "open" if YES_NO.match(sentence) else None


def open_topic(sentence: str) -> str | None:
    """Question about what the children still have to do today."""
    if not (topic := LEARNING_TOPIC.search(sentence)) or not (is_question(sentence) or LIST_THEM.match(sentence)):
        return None
    if not ALL_DONE.match(sentence) and (not STILL_TO_DO.search(sentence) or OTHER_MATTER.search(sentence)):
        return None
    return "open_cards" if topic["cards"] else "still_open"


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
    if any(pattern.fullmatch(sentence) for pattern in WHICH_MODE):
        return "hot_water", "mode"
    for patterns, done in (MODE_IS, True), (SET_MODE, False):
        if not is_question(text) and (match := next(filter(None, (pattern.fullmatch(sentence) for pattern in patterns)), None)):
            return "hot_water", "enter_mode", next(option for pattern, option in MODES if re.fullmatch(pattern, match["mode"])), done
    if match := STUDY.fullmatch(sentence):
        return "mathemarch", "study", match["child"]
    for patterns, question in (PLAN, "plan"), (OPEN_WORK, "still_open"), (OPEN_CARDS, "open_cards"):
        for pattern in patterns:
            if match := pattern.fullmatch(sentence):
                child = match.groupdict().get("child")
                return "mathemarch", question, "ich" if child in ("mir", "mich") else child
    if topic := open_topic(sentence):
        return "mathemarch", "about", topic, sentence, yes_or_no(sentence)
    if match := CHILD_DONE.fullmatch(sentence):
        return "mathemarch", "finished", match["child"]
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
