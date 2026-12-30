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

    def contents(self) -> tuple[bool | None, str, int | None, bool, bool]:
        """Presence, name of the room, deck, whether the room is doubtful and whether the beacon counts.

        One that lies around says nothing about its person: it still tells its room, but no presence.
        """
        stay, counts = self.presence.stays.get(self.label), self.presence.m.movement.counts(self.label)
        if stay is None or not stay.present:
            return (stay.present if stay and counts else None), "", None, False, counts
        room = self.presence.m.location.area_name(stay.area) if stay.area else ""
        return True if counts else None, room, stay.deck, bool(room) and stay.unsure, counts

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
        present, room, _, unsure, _ = self.shown
        return present and (f"{room} (unsicher)" if unsure else room) or super().state

    @property
    def extra_state_attributes(self) -> dict:
        _, room, deck, unsure, counts = self.shown
        return {"room": room or None, "deck": deck, "unsure": unsure, "counts": counts, **self.position()}

    def position(self) -> dict[str, float]:
        """Coordinates of the zone while the beacon is there.

        The person takes over this tracker before the one of the phone, and integrations such as DB Info
        need coordinates of the person. Away from home there are none, so that those of the phone count.
        """
        zones = self.state_attributes["in_zones"]
        zone = self.hass.states.get(zones[0]) if zones else None
        return {key: zone.attributes[key] for key in ("latitude", "longitude") if key in zone.attributes} if zone else {}
