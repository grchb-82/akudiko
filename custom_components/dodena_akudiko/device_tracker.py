"""Device tracker of a beacon; it can be assigned to a person in Home Assistant."""
from __future__ import annotations

from homeassistant.components.device_tracker import BaseScannerEntity, SourceType
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .presence import tracked, tracker_id


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    presence = entry.runtime_data.management.presence
    trackers: dict[str, BeaconTracker] = {}

    @callback
    def refresh() -> None:
        """Follow the registrations, then publish changed rooms."""
        labels = tracked(entry.options)
        for label in trackers.keys() - set(labels):
            del trackers[label]
        remove_devices(hass, entry, labels)
        new = [BeaconTracker(presence, label) for label in labels if label not in trackers]
        for tracker in trackers.values():
            tracker.publish()
        trackers.update((tracker.label, tracker) for tracker in new)
        if new:
            async_add_entities(new)

    presence.listeners.append(refresh)
    entry.async_on_unload(lambda: presence.listeners.remove(refresh))
    refresh()


def remove_devices(hass: HomeAssistant, entry: ConfigEntry, labels: list[str]) -> None:
    """Remove trackers of revoked beacons together with their entities."""
    registry = dr.async_get(hass)
    wanted = {(DOMAIN, tracker_id(label)) for label in labels}
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        if not device.identifiers & wanted:
            registry.async_remove_device(device.id)


class BeaconTracker(BaseScannerEntity):
    """State is the room, "home" without a known room, or "not_home"."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_should_poll = False
    _attr_source_type = SourceType.BLUETOOTH_LE

    def __init__(self, presence, label: str) -> None:
        self.presence = presence
        self.label = label
        self._attr_unique_id = tracker_id(label)
        self._attr_device_info = DeviceInfo(
            entry_type=DeviceEntryType.SERVICE, identifiers={(DOMAIN, tracker_id(label))},
            manufacturer="DODENA", model="Beacon", name=f"Beacon {label}")
        self.shown = self.contents()

    def contents(self) -> tuple[bool | None, str, int | None]:
        """Presence, name of the room and deck."""
        stay = self.presence.stays.get(self.label)
        if stay is None or not stay.present:
            return (stay.present if stay else None), "", None
        return True, self.presence.m.location.area_name(stay.area) if stay.area else "", stay.deck

    @callback
    def publish(self) -> None:
        contents = self.contents()
        if contents != self.shown:
            self.shown = contents
            if self.hass:
                self.async_write_ha_state()

    @property
    def is_connected(self) -> bool | None:
        return self.shown[0]

    @property
    def state(self) -> str | None:
        """The person takes this state over and still counts as being at home."""
        return self.shown[1] or super().state

    @property
    def extra_state_attributes(self) -> dict:
        _, room, deck = self.shown
        return {"room": room or None, "deck": deck}
