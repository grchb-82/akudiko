"""The thermostat of a room: which one is meant, what it is told, and in words why that fails."""
from __future__ import annotations

import re

from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar, entity_registry as er

from .const import CONFIRMED, THERMOSTAT_CONFIG_NAME
from .policy import Denied, setpoint_limits, setpoint_step

# Reason of a refusal -> spoken after the name, and shown on the display.
REASONS = {
    "target not approved": ("ist in AKUDIKO nicht freigegeben", "NICHT FREIGEGEBEN"),
    "individual release required": ("muss in AKUDIKO einzeln freigegeben werden", "EINZELN FREIGEBEN"),
    "not a direct entity": ("ist eine Gruppe und kann nicht verwendet werden", "GRUPPE GESPERRT"),
    "target area missing": ("ist in Home Assistant keinem Bereich zugeordnet", "BEREICH FEHLT"),
    "conflicting area assignment": ("hat einen anderen Bereich als das zugehörige Gerät", "BEREICH PRÜFEN"),
    "touch is local only": ("gehört in Home Assistant zu einem anderen Bereich", "ANDERER BEREICH"),
    "unclassified target": ("liegt in einem Raum, der in AKUDIKO nicht freigegeben ist", "RAUM GESPERRT"),
    "private quarters": ("liegt in einem fremden Privatquartier", "PRIVATQUARTIER"),
    "unknown entity": ("gibt es in Home Assistant nicht", "UNBEKANNT"),
    "unavailable": ("ist nicht erreichbar", "NICHT ERREICHBAR"),
    "not the room of the request": ("ist nicht in diesem Raum. Nenne bitte den Raum", "ANDERER RAUM"),
    "thermostat is off": ("ist ausgeschaltet", "AUSGESCHALTET"),
    "no single setpoint": ("hat in dieser Betriebsart keinen einzelnen Sollwert", "KEIN SOLLWERT"),
    "setpoint outside limits": ("lässt diese Temperatur nicht zu", "GRENZE ERREICHT"),
    "thermostat cannot be switched": ("lässt sich nicht ein- und ausschalten", "NICHT SCHALTBAR"),
    "unknown preset": ("bietet diese Voreinstellung nicht an", "NICHT MÖGLICH"),
}
FALLBACK = ("hat das nicht angenommen", "ABGELEHNT")
# A word in the name of a plug that makes it a heater, e.g. "Heizung Büro" or "Infrarotheizung"
HEATER = re.compile(r"\w*(?:heizung|heizlüfter|heizkörper|heizstrahler|heizgerät|radiator|konvektor|heater)", re.IGNORECASE)
PLUGS = ("switch", "input_boolean")
# Spoken words -> names used by thermostats
PRESETS = {
    "eco": ("eco", "eko", "echo", "öko", "sparen", "sparmodus", "energiesparen", "energiesparmodus"),
    "comfort": ("komfort", "comfort", "behaglich"), "away": ("abwesend", "abwesenheit", "weg", "away", "unterwegs"),
    "boost": ("boost", "bust", "schnellheizen"), "sleep": ("schlaf", "schlafen", "nacht", "sleep"),
    "home": ("zuhause", "zu hause", "anwesend", "home"), "activity": ("aktivität", "aktiv", "activity"),
    "none": ("ohne", "keine", "normal", "manuell", "ohne voreinstellung", "keine voreinstellung"),
    "frost": ("frost", "frostschutz"), "frost_protection": ("frost", "frostschutz"),
}


def spoken(value: float) -> str:
    return f"{value:.1f}".removesuffix(".0").replace(".", ",")


def find_preset(offered, wanted: str) -> str | None:
    """Preset of the thermostat for a spoken name."""
    wanted = " ".join(wanted.casefold().split())
    offered = [preset for preset in offered or () if isinstance(preset, str)]
    for preset in offered:
        if wanted in (preset.casefold(), preset.casefold().replace("_", " ")):
            return preset
    return next((preset for preset in offered if wanted in PRESETS.get(preset.casefold(), ())), None)


def known_preset(wanted: str) -> bool:
    """Whether a word is one of the usual presets, so no language model is needed to understand it."""
    return any(wanted.casefold() in names for names in PRESETS.values())


class Thermostats:
    def __init__(self, management):
        self.m = management
        self.c = management.c

    def name(self, entity_id: str) -> str:
        state = self.c.hass.states.get(entity_id)
        return state.name if state else entity_id

    def explain(self, entity_id: str, reason: object) -> str:
        """One sentence that says why a thermostat could not be used."""
        state, text = self.c.hass.states.get(entity_id), str(reason)
        if state and text == "setpoint outside limits":
            lower, upper = setpoint_limits(state.attributes)
            return f"{state.name} lässt nur {spoken(lower)} bis {spoken(upper)} Grad zu."
        if state and text == "unsupported setpoint increment":
            return f"{state.name} lässt sich nur in Schritten von {spoken(setpoint_step(state.attributes))} Grad einstellen."
        return f"{self.name(entity_id)} {REASONS.get(text, FALLBACK)[0]}."

    @staticmethod
    def notice(reason: object) -> str:
        """The same for the display of the device."""
        return REASONS.get(str(reason), FALLBACK)[1]

    def heaters(self, area: str) -> list[str]:
        """Plugs of a room that switch a heater, without the settings of other devices."""
        registry = er.async_get(self.c.hass)
        return [entity_id for domain in PLUGS for entity_id in self.c.entities_of(domain, area)
                if not registry.async_get(entity_id).entity_category
                and any(map(HEATER.fullmatch, re.split(r"[\W_]+", self.name(entity_id))))]

    def of_room(self, pod: str, room: str | None = None, switching: bool = False) -> tuple[str | None, str]:
        """Thermostat of a room, by default that of the device, or a sentence about the problem.

        For switching, a heater on a plug counts if the room has no thermostat.
        """
        origin = self.c.verify_origin(pod)
        area = origin if room is None else self.c.area_by_name(room)
        assigned = self.m.state(pod, "text", THERMOSTAT_CONFIG_NAME) if area == origin else ""
        found = self.c.entities_of("climate", area)
        if assigned and assigned not in found:
            found.insert(0, assigned)
        kind = "Thermostate"
        if switching and not found:
            found, kind = self.heaters(area), "Heizungen"
        allowed = [entity_id for entity_id in found if self.c.permitted(pod, entity_id)]
        if assigned in allowed:
            return assigned, ""
        if len(allowed) == 1:
            return allowed[0], ""
        if allowed:
            return None, f"Hier gibt es mehrere {kind}: {', '.join(map(self.name, allowed))}. Nenne bitte den Namen."
        if not found:
            title = ar.async_get(self.c.hass).async_get_area(area)
            return None, f"Im Raum {title.name if title else 'dieses Geräts'} gibt es kein Thermostat."
        first = assigned or found[0]
        try:
            self.c.require(pod, first, write=True)
        except Denied as err:
            return None, self.explain(first, err)
        return None, self.explain(first, "")

    async def control(self, pod: str, operation: str, value: object = None, room: str | None = None,
                      context: Context | None = None) -> str:
        """Carry out a voice command; the confirmation or a sentence is returned."""
        entity_id, problem = self.of_room(pod, room, switching=operation in {"turn_on", "turn_off"})
        if entity_id is None:
            return problem
        try:
            if operation == "set_preset_mode":
                value = find_preset(self.c.hass.states.get(entity_id).attributes.get("preset_modes"), str(value))
                if value is None:
                    raise Denied("unknown preset")
            await self.c.command(pod, entity_id, operation, value=value, context=context)
        except Denied as err:
            return self.explain(entity_id, err)
        except (HomeAssistantError, TimeoutError):
            return self.explain(entity_id, "")
        return CONFIRMED

    def status(self, pod: str, room: str | None = None) -> dict:
        """Values for the language model."""
        entity_id, problem = self.of_room(pod, room)
        if entity_id is None:
            return {"say": problem}
        state = self.c.hass.states.get(entity_id)
        return {"name": state.name, "mode": state.state, **{key: state.attributes.get(key) for key in (
            "current_temperature", "temperature", "preset_mode", "preset_modes")}}
