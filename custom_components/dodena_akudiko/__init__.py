"""Central AKUDIKO management and fail-closed control routing."""

from __future__ import annotations

import probatio as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import llm

from .const import DOMAIN
from .coordinator import Coordinator
from .llm_api import AkudikoAPI
from .policy import Denied


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = Coordinator(hass, entry)
    entry.runtime_data = coordinator
    entry.async_on_unload(llm.async_register_api(hass, AkudikoAPI(hass, coordinator)))
    entry.async_on_unload(hass.bus.async_listen(EVENT_STATE_CHANGED, coordinator.state_changed))

    async def options_updated(_hass: HomeAssistant, _entry: ConfigEntry) -> None:
        coordinator.anchor_samples.clear()

    entry.async_on_unload(entry.add_update_listener(options_updated))

    async def sync(call: ServiceCall) -> None:
        # Explicit admin user required; context-less calls and automations do
        # not inherit administrative permission.
        user = await hass.auth.async_get_user(call.context.user_id) if call.context.user_id else None
        if not user or not user.is_admin:
            raise HomeAssistantError("AKUDIKO: administrator required")
        try:
            await coordinator.sync_room_sources(call.data["device_id"], call.context)
        except Denied as err:
            raise HomeAssistantError(f"AKUDIKO: {err}") from err

    hass.services.async_register(DOMAIN, "sync_room_sources", sync,
                                 schema=vol.Schema({vol.Required("device_id"): str}))
    entry.async_on_unload(lambda: hass.services.async_remove(DOMAIN, "sync_room_sources"))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = entry.runtime_data
    coordinator.active = False
    coordinator.anchor_samples.clear()
    return True
