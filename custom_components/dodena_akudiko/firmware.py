"""Firmware of the devices: the present version on GitHub, and how ESPHome builds and installs it.

The device profile in ESPHome loads the firmware from GitHub. Home Assistant only compares the versions
and starts what "Install" in ESPHome does as well. Nothing is ever installed without being asked.
"""
from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
import re

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import REPOSITORY

_LOGGER = logging.getLogger(__name__)
ADDRESS = f"https://raw.githubusercontent.com/{REPOSITORY}/main/esphome/akudiko/version.yaml"
VERSION = re.compile(r"^\s*firmware_version:\s*[\"']?(\d{1,4}\.\d{1,4}\.\d{1,4})[\"']?\s*$", re.MULTILINE)
LARGEST = 4096                         # bytes; the file is much smaller
LOOK = timedelta(hours=6)
BUILD_LOCK = "esphome_update_lock"     # shared with the ESPHome integration: one build at a time
RESTART, STEP = 180.0, 3.0             # seconds until a device reports its new version, and between two looks
NO_ESPHOME = "ESPHome kennt dieses Gerät nicht. Das ESPHome-Add-on muss laufen und das Geräteprofil enthalten."
BUSY = "Gerade klingelt ein Wecker oder ein Alarm ist aktiv. Bitte später noch einmal versuchen."
NOT_BUILT = "ESPHome konnte die Firmware nicht bauen. Der Grund steht in ESPHome unter den Firmware-Aufgaben."
NOT_SENT = "Die Firmware wurde gebaut, konnte aber nicht übertragen werden. Ist das Gerät erreichbar?"
SAME = ("Das Gerät meldet weiter die Version {}. Lädt sein Profil in ESPHome die Firmware schon von GitHub? "
        "Siehe README, Abschnitt „Firmware von GitHub laden“.")


class Versions(DataUpdateCoordinator[str]):
    """Looks for the version on GitHub, but only while an update entity is in use."""

    def __init__(self, hass: HomeAssistant, entry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name="AKUDIKO firmware version", update_interval=LOOK)

    async def _async_update_data(self) -> str:
        try:
            async with asyncio.timeout(15), async_get_clientsession(self.hass).get(ADDRESS) as response:
                response.raise_for_status()
                text = (await response.content.read(LARGEST)).decode("utf-8", "replace")
        except (aiohttp.ClientError, TimeoutError) as err:
            raise UpdateFailed(f"GitHub could not be reached: {type(err).__name__}") from err
        if (match := VERSION.search(text)) is None:
            raise UpdateFailed("GitHub does not name a version")
        return match[1]


class Firmware:
    """Installed firmware of one device."""

    def __init__(self, management, pod: str) -> None:
        self.m = management
        self.hass = management.c.hass
        self.pod = pod

    def info(self):
        """What the device has told about itself when it connected to Home Assistant."""
        device = dr.async_get(self.hass).async_get(self.pod)
        entry = self.hass.config_entries.async_get_entry(device.config_entry_id) if device else None
        return getattr(getattr(entry, "runtime_data", None), "device_info", None) if entry and entry.domain == "esphome" else None

    def version(self) -> str | None:
        return getattr(self.info(), "project_version", None) or None

    def builder(self) -> tuple[object, str] | None:
        """Connection to ESPHome and the file name of the device profile."""
        try:
            from homeassistant.components.esphome.dashboard import async_get_dashboard
            dashboard = async_get_dashboard(self.hass)
            known, node = dashboard.data or {}, self.info().name
        except (ImportError, AttributeError):
            return None
        # The device adds the end of its MAC address to the name of the profile.
        names = [name for name in known if name == node or re.fullmatch(rf"{re.escape(name)}-[0-9a-f]{{6}}", node)]
        return (dashboard.api, known[max(names, key=len)]["configuration"]) if names else None

    async def install(self) -> None:
        """Build and transfer the firmware, then wait until the device reports its version."""
        if (found := self.builder()) is None:
            raise HomeAssistantError(NO_ESPHOME)
        self.check()
        (api, profile), before = found, self.version()
        try:
            async with self.hass.data.setdefault(BUILD_LOCK, asyncio.Lock()):
                if not await api.compile(profile):
                    raise HomeAssistantError(NOT_BUILT)
                # Building takes minutes.
                self.check()
                if not await api.upload(profile, self.m.calls.address(self.pod) or "OTA"):
                    raise HomeAssistantError(NOT_SENT)
        except aiohttp.ClientError as err:
            raise HomeAssistantError(NOT_BUILT) from err
        for _ in range(int(RESTART / STEP)):
            await asyncio.sleep(STEP)
            if self.version() not in (None, before):
                return
        raise HomeAssistantError(SAME.format(before))

    def check(self) -> None:
        """The device restarts, which must not end an alarm."""
        if not self.m.quiet(self.pod):
            raise HomeAssistantError(BUSY)
