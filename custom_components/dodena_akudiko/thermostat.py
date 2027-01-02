"""The thermostat of a room: which one is meant, what it is told, and in words why that fails."""
from __future__ import annotations

import re

from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar, entity_registry as er

from .const import CONFIRMED, THERMOSTAT_CONFIG_NAME
from .policy import Denied, setpoint_limits, setpoint_step
from .refusal import REQUIRED, Refusal, notice_of, refusal

# A word in the name of a plug that makes it a heater, e.g. "Heizung Büro" or "Infrarotheizung"
HEATER = re.compile(r"\w*(?:heizung|heizlüfter|heizkörper|heizstrahler|heizgerät|radiator|konvektor|heater)", re.IGNORECASE)
PLUGS = ("switch", "input_boolean")
# Spoken words -> names used by thermostats
PRESETS = {
    "eco": ("eco", "eko", "echo", "öko", "sparen", "sparmodus", "energiesparen", "energiesparmodus"),
    "comfort": ("komfort", "comfort", "behaglich"), "away": ("abwesend", "abwesenheit", "weg", "away", "unterwegs"),
    "boost": ("boost", "bust", "schnellheizen"), "sleep": ("schlaf", "schlafen", "nacht", "nachtabsenkung", "sleep"),
    "home": ("zuhause", "zu hause", "anwesend", "home"), "activity": ("aktivität", "aktiv", "activity"),
    "none": ("ohne", "keine", "normal", "manuell", "ohne voreinstellung", "keine voreinstellung"),
    "frost": ("frost", "frostschutz"), "frost_protection": ("frost", "frostschutz"),
}


# "Schlafmodus", "Modus Schlaf" and "Schlaf" are the same.
KIND_BEFORE = re.compile(r"^(?:(?:den|die|das) )?(?:modus|voreinstellung|betriebsart|programm) ")
KIND_AFTER = re.compile(r"s?[- ]?(?:modus|betrieb|programm)$")


def spoken(value: float) -> str:
    return f"{value:.1f}".removesuffix(".0").replace(".", ",")


def own_names(preset: str) -> set[str]:
    """How the thermostat itself calls a preset."""
    return {preset.casefold(), preset.casefold().replace("_", " ")}


def preset_names(wanted: str) -> set[str]:
    """A spoken name, also without the word that only says that it is a preset."""
    wanted = KIND_BEFORE.sub("", " ".join(wanted.casefold().split()))
    return {wanted, KIND_AFTER.sub("", wanted)}


def find_preset(offered, wanted: str) -> str | None:
    """Preset of the thermostat for a spoken name."""
    names = preset_names(wanted)
    offered = [preset for preset in offered or () if isinstance(preset, str)]
    return (next((preset for preset in offered if names & own_names(preset)), None)
            or next((preset for preset in offered if names & set(PRESETS.get(preset.casefold(), ()))), None))


def presets_in(sentence: str, presets) -> list[str]:
    """Those presets that a sentence names."""
    def named(preset: str) -> bool:
        names = "|".join(map(re.escape, own_names(preset) | set(PRESETS.get(preset.casefold(), ()))))
        return re.search(rf"(?<![\w-])(?:{names})(?:s?[- ]?(?:modus|betrieb|programm))?(?![\w-])", sentence) is not None
    return [preset for preset in presets or () if isinstance(preset, str) and named(preset)]


def known_preset(wanted: str) -> bool:
    """Whether a word is one of the usual presets, so no language model is needed to understand it."""
    return any(not preset_names(wanted).isdisjoint(names) for names in PRESETS.values())


class Thermostats:
    def __init__(self, management):
        self.m = management
        self.c = management.c

    def name(self, entity_id: str) -> str:
        state = self.c.hass.states.get(entity_id)
        return state.name if state else entity_id

    def explain(self, entity_id: str, reason: object) -> Refusal:
        """One sentence that says why a thermostat could not be used."""
        state, text = self.c.hass.states.get(entity_id), str(reason)
        if state and text == "setpoint outside limits":
            lower, upper = setpoint_limits(state.attributes)
            return Refusal(f"{state.name} lässt nur {spoken(lower)} bis {spoken(upper)} Grad zu.",
                           f"NUR {spoken(lower)} BIS {spoken(upper)} °C")
        if state and text == "unsupported setpoint increment":
            step = spoken(setpoint_step(state.attributes))
            return Refusal(f"{state.name} lässt sich nur in Schritten von {step} Grad einstellen.", f"SCHRITTE VON {step} °C")
        return refusal(self.name(entity_id), text)

    @staticmethod
    def notice(reason: object) -> str:
        """The same for the display of the device."""
        return notice_of(reason) or "ABGELEHNT"

    def heaters(self, area: str) -> list[str]:
        """Plugs of a room that switch a heater, without the settings of other devices."""
        registry = er.async_get(self.c.hass)
        return [entity_id for domain in PLUGS for entity_id in self.c.entities_of(domain, area)
                if not registry.async_get(entity_id).entity_category and self.is_heater(entity_id)]

    def is_heater(self, entity_id: str) -> bool:
        """Whether a plug is called like a heater."""
        return entity_id.partition(".")[0] in PLUGS and any(map(HEATER.fullmatch, re.split(r"[\W_]+", self.name(entity_id))))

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
        if not allowed and any(self.c.code_missing(pod, entity_id) for entity_id in found):
            return None, REQUIRED
        if assigned in allowed:
            return assigned, ""
        if len(allowed) == 1:
            return allowed[0], ""
        if allowed:
            return None, f"Hier gibt es mehrere {kind}: {', '.join(map(self.name, allowed))}. Nenne bitte den Namen."
        if not found:
            title = ar.async_get(self.c.hass).async_get_area(area)
            return None, Refusal(f"Im Raum {title.name if title else 'dieses Geräts'} gibt es kein Thermostat.",
                                 "KEIN THERMOSTAT")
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
        if operation == "set_preset_mode":
            value = self.meant_preset(pod, entity_id, str(value))
        try:
            if operation == "set_preset_mode":
                if value is None:
                    raise Denied("unknown preset")
            await self.c.command(pod, entity_id, operation, value=value, context=context)
        except Denied as err:
            return self.explain(entity_id, err)
        except (HomeAssistantError, TimeoutError):
            return self.explain(entity_id, "")
        return CONFIRMED

    def meant_preset(self, pod: str, entity_id: str, wanted: str) -> str | None:
        """Offered preset for a name. What the language model names instead of the words of the user does not count."""
        offered = self.c.hass.states.get(entity_id).attributes.get("preset_modes")
        found, sentence = find_preset(offered, wanted), self.m.scope.sentence(pod)
        if sentence is None or found in (said := presets_in(sentence, offered)):
            return found
        if len(said) == 1:
            return said[0]
        if found and not said and not presets_in(sentence, PRESETS):
            raise Denied("preset not named")
        return None

    async def start(self, pod: str, preset: str, room: str | None = None, context: Context | None = None) -> str:
        """Switch a thermostat on and choose a preset; neither happens if it does not offer this preset."""
        entity_id, problem = self.of_room(pod, room)
        if entity_id is None:
            return problem
        if find_preset(self.c.hass.states.get(entity_id).attributes.get("preset_modes"), preset) is None:
            return self.explain(entity_id, "unknown preset")
        reply = await self.control(pod, "turn_on", None, room, context)
        return await self.control(pod, "set_preset_mode", preset, room, context) if reply == CONFIRMED else reply

    async def change(self, pod: str, degrees: float, room: str | None = None, context: Context | None = None) -> str | None:
        """Raise or lower the setpoint; the new one is told, because nobody has named it. None if the heating is off."""
        entity_id, problem = self.of_room(pod, room)
        if entity_id is None:
            return problem
        state = self.c.hass.states.get(entity_id)
        present = state.attributes.get("temperature")
        if state.state == "off":
            return None
        if not isinstance(present, (int, float)):
            return self.explain(entity_id, "no single setpoint")
        step = setpoint_step(state.attributes)
        wanted = present + max(1, round(abs(degrees) / step)) * step * (1 if degrees > 0 else -1)
        lower, upper = setpoint_limits(state.attributes)
        wanted = max(lower, min(upper, wanted))
        if wanted == present:
            return self.explain(entity_id, "setpoint outside limits")
        reply = await self.control(pod, "set_temperature", round(wanted, 2), room, context)
        return f"Heizung auf {spoken(wanted)} Grad." if reply == CONFIRMED else reply

    def status(self, pod: str, room: str | None = None) -> dict:
        """Values for the language model."""
        entity_id, problem = self.of_room(pod, room)
        if entity_id is None:
            return {"say": problem}
        state = self.c.hass.states.get(entity_id)
        return {"name": state.name, "mode": state.state, **{key: state.attributes.get(key) for key in (
            "current_temperature", "temperature", "preset_mode", "preset_modes")}}
