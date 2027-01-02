"""DODENA hot water heat pump and DODENA Zyxel: state of the hot water and of the Wi-Fi."""
from __future__ import annotations

import logging
import re

import voluptuous as vol

from homeassistant.core import State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from ..crew import CAPTAIN, FIRST_OFFICER
from ..refusal import Refusal
from .page import Card, Page
from .source import Source
from .values import MISSING, amount, by_device, listing, moment, number, plain, spoken_number, stable_key

_LOGGER = logging.getLogger(__name__)
MODE = "operation_mode"            # key of the selection with the mode
NO_MODE = "Unbekannt"              # option of the integration as long as nobody has entered a mode
BY_HAND = "Am Gerät bitte selbst umstellen."
ONE_DEVICE = "Dafür muss genau eine Wärmepumpe eingerichtet sein."
MAC = re.compile(r"(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}", re.IGNORECASE)


class HotWater(Source):
    key = "hot_water"
    title = "DODENA Hot Water Heat Pump"
    topics = "hot water: temperature, amount, shower time, heating, consumption, faults and maintenance"
    domain = "dodena_brauchwasser_wp"
    keys = ("temperatur_geschaetzt", "zieltemperatur_effektiv", "warmwasservorrat_fuellstand",
            "warmwasservorrat_duschdauer", "warmwasservorrat_zielmenge", "betriebszustand", "stromversorgung",
            "heizung_aktiv", "heizstab_aktiv", "leistung", "restheizdauer", "naechster_heizbeginn", "verbrauch_tag",
            "verbrauch_monat", "kalt", "strom_aus", "datenfehler", "heizstab_warnung", "wartung_faellig",
            "fehlercode", "fehlerbeschreibung")

    def selection(self) -> State | None:
        """The mode as entered in the integration. It does not control the heat pump but tells how to calculate."""
        found = [state for entity in er.async_get(self.hass).entities.values()
                 if entity.platform == self.domain and entity.domain == "select" and not entity.disabled_by and stable_key(entity) == MODE
                 and (state := self.hass.states.get(entity.entity_id)) and state.state != "unavailable"]
        return found[0] if len(found) == 1 else None

    @staticmethod
    def modes(selection: State) -> list[str]:
        return [str(option) for option in selection.attributes.get("options") or [] if option != NO_MODE]

    async def mode(self, pod: str) -> str:
        """Which mode is entered."""
        if (selection := self.selection()) is None:
            return ONE_DEVICE
        if selection.state in MISSING or selection.state == NO_MODE:
            return "Für das Warmwasser ist noch keine Betriebsart eingetragen."
        return f"Für das Warmwasser ist {spoken_mode(selection.state)} eingetragen."

    async def read(self, about: str | None = None) -> dict:
        """The mode belongs to the facts for the language model as well."""
        found, selection = await super().read(about), self.selection()
        if selection and self.modes(selection):
            mode = "unbekannt" if selection.state in MISSING or selection.state == NO_MODE else selection.state
            found["facts"] = [{"name": "Eingetragene Betriebsart", "value": mode}, *found["facts"]]
        return found

    async def enter_mode(self, pod: str, wanted: str, done: bool) -> str:
        """Enter a mode by voice. "done" says that the heat pump already has it."""
        selection = self.selection()
        if selection is not None and wanted == selection.state:
            return f"{spoken_mode(wanted)} ist schon eingetragen."
        reply = await self.set_mode(pod, wanted)
        return reply if done or isinstance(reply, Refusal) else f"{reply} {BY_HAND}"

    async def set_mode(self, pod: str, wanted: str) -> str:
        """Only for the captain and Number One, because a wrong entry spoils the estimated values."""
        if problem := self.m.crew.forbidden(pod):
            return problem
        if (selection := self.selection()) is None:
            return Refusal(ONE_DEVICE, "NICHT EINDEUTIG")
        if wanted not in (modes := self.modes(selection)):
            return Refusal(f"{spoken_mode(wanted)} gibt es hier nicht. Möglich sind {listing([spoken_mode(mode) for mode in modes])}.", "NICHT MÖGLICH")
        try:
            await self.hass.services.async_call("select", "select_option", {"entity_id": selection.entity_id, "option": wanted}, blocking=True)
        except (HomeAssistantError, vol.Invalid) as err:
            _LOGGER.warning("The mode could not be entered: %s", type(err).__name__)
            return Refusal("Die Betriebsart wurde nicht angenommen.", "NICHT ANGENOMMEN")
        return f"{spoken_mode(wanted)} ist eingetragen."

    async def page(self, pod: str) -> Page:
        """Estimated amount and temperature, and the mode that can be entered here."""
        devices, selection = by_device(self.values()), self.selection()
        states = next(iter(devices.values())) if len(devices) == 1 else {}
        level, shower, warm = (number(states[key].state) if key in states else None for key in (
            "warmwasservorrat_fuellstand", "warmwasservorrat_duschdauer", "temperatur_geschaetzt"))
        degrees = "" if warm is None else f"{round(warm)} °C"
        lines = [("Duschen", f"{round(shower)} min")] if shower is not None else []
        modes = self.modes(selection) if selection else []
        if selection:
            lines.append(("Betriebsart", "--" if selection.state in MISSING or selection.state == NO_MODE else selection.state))
        if level is None:
            card = Card("Temperatur", spoken_number(warm, 0) if warm is not None else "", "°C" if warm is not None else "", lines=tuple(lines))
        else:
            card = Card("Füllstand", str(round(level)), "%", degrees, level, tuple(lines))
        return Page((card,), modes=tuple(modes), mode=modes.index(selection.state) if selection and selection.state in modes else -1)

    async def enough(self, pod: str) -> str | None:
        """Temperature and amount of the hot water, all of them estimated values."""
        devices = by_device(self.values())
        if len(devices) != 1:
            return None
        states, = devices.values()
        level, shower, warm = (number(states[key].state) if key in states else None for key in (
            "warmwasservorrat_fuellstand", "warmwasservorrat_duschdauer", "temperatur_geschaetzt"))
        parts = []
        if level is not None:
            parts.append(f"Der Warmwasserspeicher ist zu etwa {amount(level, '%', 0)} gefüllt"
                         + (f", das reicht für etwa {amount(shower, 'min', 0)} Duschen." if shower is not None else "."))
        elif shower is not None:
            parts.append(f"Das warme Wasser reicht für etwa {amount(shower, 'min', 0)} Duschen.")
        if warm is not None:
            parts.append(f"Das Wasser hat geschätzt {amount(warm, '°C', 0)}.")
        return " ".join(parts) or None


class Network(Source):
    """Names of devices tell a lot about the residents, therefore only for the administrators."""
    key = "network"
    title = "DODENA Zyxel"
    topics = "Wi-Fi network: access points, number of devices, new devices"
    domain = "dodena_zyxel"
    ranks = (CAPTAIN, FIRST_OFFICER)
    keys = ("aps", "online", "offline", "clients", "band24", "band5", "weak_clients", "new_clients_24h",
            "new_clients_7d", "last_new_client", "last_new_client_time", "last_new_client_ap")

    def values(self):
        # A device without a name is reported with its hardware address.
        return [value for value in super().values()
                if value.state.domain == "sensor" and not MAC.search(value.state.state)]

    async def page(self, pod: str) -> Page:
        states = {value.key: value.state.state for value in self.values()}
        known = {key: round(found) for key, state in states.items() if (found := number(state)) is not None}
        if "clients" not in known:
            return Page(())
        lines = []
        if "aps" in known:
            lines.append(("Access Points", f"{known['online']}/{known['aps']}" if "online" in known else str(known["aps"])))
        if "new_clients_24h" in known:
            lines.append(("Neu heute", str(known["new_clients_24h"])))
        return Page((Card("Geräte", str(known["clients"]), "online", lines=tuple(lines)),))

    async def new_devices(self, pod: str) -> str | None:
        states = {value.key: value.state for value in self.values()}
        count = number(states["new_clients_24h"].state) if "new_clients_24h" in states else None
        if count is None:
            return None
        if not count:
            return "In den letzten 24 Stunden gab es kein neues Gerät im WLAN."
        text = ("In den letzten 24 Stunden gab es ein neues Gerät im WLAN." if count == 1 else
                f"In den letzten 24 Stunden gab es {amount(count, None, 0)} neue Geräte im WLAN.")
        name, seen = states.get("last_new_client"), states.get("last_new_client_time")
        stamp = dt_util.parse_datetime(seen.state) if seen else None
        return text + (f" Zuletzt {plain(name.state, 40)}, {moment(stamp)}." if name and stamp else "")


def spoken_mode(mode: str) -> str:
    """"P1 + P2" is said as "P1 und P2"."""
    return plain(mode, 20).replace(" + ", " und ")
