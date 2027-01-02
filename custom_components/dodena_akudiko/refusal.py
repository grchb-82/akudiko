"""Refusals: a sentence for people and a short form for the display of the device."""

NO_DATA = "Dazu habe ich keine Daten."
REQUIRED = "Autorisierung erforderlich."        # the device then waits for the code
CODE_MISSING = "authorization code missing"     # reason of a refusal that a spoken code would remove
NEEDS_UPDATE = "Dieser AKUDIKO braucht dafür eine neuere Firmware."
NOT_UNDERSTOOD = "Das habe ich nicht verstanden."
NOT_UNDERSTOOD_NOTICE = "NICHT VERSTANDEN"      # the display then shows this instead of a refusal
# Reason of a refusal -> spoken after a name, and shown on the display.
REASONS = {
    "target not approved": ("ist in AKUDIKO nicht freigegeben", "NICHT FREIGEGEBEN"),
    "individual release required": ("muss in AKUDIKO einzeln freigegeben werden", "EINZELN FREIGEBEN"),
    "group release required": ("ist eine Lichtgruppe und muss in AKUDIKO einzeln freigegeben werden", "EINZELN FREIGEBEN"),
    "group reaches other rooms": ("ist eine Gruppe mit Geräten ohne Bereich oder in nicht erlaubten Räumen",
                                  "GRUPPE GESPERRT"),
    "scene reaches other rooms": ("ist eine Szene, die auch Geräte in nicht erlaubten Räumen schaltet", "SZENE GESPERRT"),
    "secured scene": ("ist eine Szene mit einem Schloss, einem Tor oder einem gesperrten Gerät", "SZENE GESPERRT"),
    "secured device": ("wird aus Sicherheitsgründen nicht per Sprache bewegt", "GESPERRT"),
    "not a direct entity": ("ist eine Gruppe und kann nicht verwendet werden", "GRUPPE GESPERRT"),
    "target area missing": ("ist in Home Assistant keinem Bereich zugeordnet", "BEREICH FEHLT"),
    "conflicting area assignment": ("hat einen anderen Bereich als das zugehörige Gerät", "BEREICH PRÜFEN"),
    "touch is local only": ("gehört in Home Assistant zu einem anderen Bereich", "ANDERER BEREICH"),
    "unclassified target": ("liegt in einem Raum, der in AKUDIKO nicht freigegeben ist", "RAUM GESPERRT"),
    "private quarters": ("liegt in einem fremden Privatquartier", "PRIVATQUARTIER"),
    "only light and heating": ("lässt sich von hier aus nicht schalten. Mit deinem Code gehen dort nur Licht und Heizung", "PRIVATQUARTIER"),
    "restricted to certain persons": ("ist nur für bestimmte Personen", "NICHT BERECHTIGT"),
    "unknown entity": ("gibt es in Home Assistant nicht", "UNBEKANNT"),
    "unknown room": ("gibt es nicht", "RAUM UNBEKANNT"),
    "no switch for a light": ("ist in AKUDIKO nicht als Licht eingetragen", "NICHT ALS LICHT"),
    "not dimmable": ("lässt sich nicht dimmen", "NICHT DIMMBAR"),
    "no color": ("kann diese Farbe nicht zeigen", "KEINE FARBE"),
    "light is off": ("ist ausgeschaltet", "AUSGESCHALTET"),
    "unavailable": ("ist nicht erreichbar", "NICHT ERREICHBAR"),
    "not the room of the request": ("ist nicht in diesem Raum. Nenne bitte den Raum", "ANDERER RAUM"),
    "thermostat is off": ("ist ausgeschaltet", "AUSGESCHALTET"),
    "no single setpoint": ("hat in dieser Betriebsart keinen einzelnen Sollwert", "KEIN SOLLWERT"),
    "setpoint outside limits": ("lässt diese Temperatur nicht zu", "GRENZE ERREICHT"),
    "thermostat cannot be switched": ("lässt sich nicht ein- und ausschalten", "NICHT SCHALTBAR"),
    "unknown option": ("bietet diese Auswahl nicht an", "NICHT MÖGLICH"),
    "not offered": ("kann das nicht", "NICHT MÖGLICH"),
    "number outside limits": ("lässt diesen Wert nicht zu", "GRENZE ERREICHT"),
    "page without integration": ("gibt es hier nicht. Die Integration dazu ist nicht eingerichtet", "NICHT EINGERICHTET"),
    "unknown preset": ("bietet diese Voreinstellung nicht an", "NICHT MÖGLICH"),
}
FALLBACK = ("hat das nicht angenommen", "")
# The model asked for something that does not exist: there is no data, but nothing was refused.
NOT_FOUND = frozenset({"unknown entity", "invalid entity ID"})


class Refusal(str):
    """Sentence that says why something is refused; "notice" is its short form for the display."""
    notice: str

    def __new__(cls, sentence: str, notice: str = ""):
        text = super().__new__(cls, sentence)
        text.notice = notice
        return text


def notice_of(reason: object) -> str:
    """Short form of a reason; empty if it says nothing to the people in the room."""
    return reason.notice if isinstance(reason, Refusal) else REASONS.get(str(reason), FALLBACK)[1]


def refusal(name: str, reason: object) -> str:
    """Sentence about a device that could not be used."""
    if str(reason) == CODE_MISSING:
        return REQUIRED
    return Refusal(f"{name} {REASONS.get(str(reason), FALLBACK)[0]}.", notice_of(reason))
