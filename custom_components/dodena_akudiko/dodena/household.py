"""DODENA hot water heat pump and DODENA Zyxel: state of the hot water and of the Wi-Fi."""
from __future__ import annotations

import re

from homeassistant.util import dt as dt_util

from ..crew import CAPTAIN, FIRST_OFFICER
from .source import Source
from .values import amount, by_device, moment, number, plain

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
