"""Update entity of every AKUDIKO: shows a new firmware on GitHub and installs it on request."""
from __future__ import annotations

from datetime import timedelta

from homeassistant.components.update import UpdateDeviceClass, UpdateEntity, UpdateEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import REPOSITORY, VERSION
from .firmware import NO_ESPHOME, Firmware, Versions

SCAN_INTERVAL = timedelta(seconds=30)     # only looks at what the device has reported
PARALLEL_UPDATES = 0
FIRST = "Zuerst die Integration DODENA AKUDIKO auf Version {} bringen und Home Assistant neu starten."


def unique_id(pod: str) -> str:
    return f"firmware_{pod}"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    management, versions = entry.runtime_data.management, Versions(hass, entry)
    known: set[str] = set()

    @callback
    def refresh() -> None:
        """Follow the registered devices."""
        pods, registry = set(entry.options.get("pods", {})), er.async_get(hass)
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
            if entity.domain == "update" and entity.unique_id not in map(unique_id, pods):
                registry.async_remove(entity.entity_id)
        new = pods - known
        known.clear()
        known.update(pods)
        async_add_entities(FirmwareUpdate(Firmware(management, pod), versions) for pod in sorted(new))

    async def options_updated(_hass: HomeAssistant, _entry: ConfigEntry) -> None:
        refresh()

    entry.async_on_unload(entry.add_update_listener(options_updated))
    refresh()


class FirmwareUpdate(UpdateEntity):
    _attr_has_entity_name = True
    _attr_name = "Firmware"
    _attr_title = "DODENA AKUDIKO"
    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_release_url = f"https://github.com/{REPOSITORY}/blob/main/RELEASE_NOTES.md"

    def __init__(self, firmware: Firmware, versions: Versions) -> None:
        self.firmware = firmware
        self.versions = versions
        self.running = False
        self._attr_unique_id = unique_id(firmware.pod)
        # Shown together with the other entities of the device, which belongs to ESPHome.
        self.device_entry = dr.async_get(firmware.hass).async_get(firmware.pod)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.versions.async_add_listener(self.async_write_ha_state))
        if self.versions.data is None:
            self.versions.config_entry.async_create_background_task(
                self.hass, self.versions.async_request_refresh(), "akudiko_firmware_version")

    async def async_update(self) -> None:
        """The properties read everything, this only lets Home Assistant look at them."""

    @property
    def available(self) -> bool:
        return self.running or self.firmware.version() is not None

    @property
    def installed_version(self) -> str | None:
        return self.firmware.version()

    @property
    def latest_version(self) -> str | None:
        return self.versions.data

    @property
    def supported_features(self) -> UpdateEntityFeature:
        return UpdateEntityFeature.INSTALL if self.running or self.firmware.builder() else UpdateEntityFeature(0)

    @property
    def in_progress(self) -> bool:
        return self.running

    @property
    def release_summary(self) -> str | None:
        """What has to be done first."""
        latest = self.versions.data
        if latest and self.version_is_newer(latest, VERSION):
            return FIRST.format(latest)
        return None if self.running or self.firmware.builder() else NO_ESPHOME

    async def async_install(self, version: str | None, backup: bool, **kwargs) -> None:
        self.running = True
        self.async_write_ha_state()
        try:
            await self.firmware.install()
        finally:
            self.running = False
            self.async_write_ha_state()
