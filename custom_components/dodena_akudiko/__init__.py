"""Central AKUDIKO management and fail-closed control routing."""
from __future__ import annotations

from datetime import timedelta
import probatio as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_CALL_SERVICE, EVENT_STATE_CHANGED, Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import llm
from homeassistant.helpers.event import async_track_time_interval

from . import dashboard
from .battle import store as battle_store
from .briefing import store as briefing_store
from .const import DOMAIN, FORMER_TITLE
from .coordinator import Coordinator
from .dodena_tools import DodenaAPI
from .doorbell_patterns import store as doorbell_store
from .floor_plan import fill
from .messages import store as message_store
from .movement import store as movement_store
from .nearest import EVENT as WAKE_WORD_EVENT
from .personal_reminders import store as reminder_store
from .policy import Denied
from .positioning import FLOOR_LOSS_RANGE
from .walls import MAX_WALLS


PLATFORMS = [Platform.CONVERSATION, Platform.DEVICE_TRACKER, Platform.TTS, Platform.UPDATE]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if entry.title == FORMER_TITLE:
        hass.config_entries.async_update_entry(entry, title="AKUDIKO")
    coordinator = Coordinator(hass, entry)
    entry.runtime_data = coordinator
    management = coordinator.management
    entry.async_on_unload(llm.async_register_api(hass, DodenaAPI(hass, coordinator)))
    entry.async_on_unload(hass.bus.async_listen(EVENT_STATE_CHANGED, coordinator.state_changed))
    entry.async_on_unload(hass.bus.async_listen(EVENT_CALL_SERVICE, management.radio.service_called))
    entry.async_on_unload(hass.bus.async_listen(WAKE_WORD_EVENT, management.nearest.heard))
    entry.async_on_unload(async_track_time_interval(hass,management.update_summaries,timedelta(seconds=10)))
    management.start_bluetooth()
    entry.async_on_unload(management.clear)

    async def options_updated(_hass: HomeAssistant, _entry: ConfigEntry) -> None:
        management.clear()
        management.start_bluetooth()
        if management.smoke_active():
            await management.broadcast("Rot")
        # Registrations and revocations reach the pods without waiting.
        await management.update_summaries()

    entry.async_on_unload(entry.add_update_listener(options_updated))

    async def admin(call: ServiceCall) -> None:
        user = await hass.auth.async_get_user(call.context.user_id) if call.context.user_id else None
        if not user or not user.is_admin:
            raise HomeAssistantError("AKUDIKO: administrator required")

    def register(name, fn, schema, response=False):
        async def handle(call):
            await admin(call)
            try:
                return await fn(call)
            except Denied as err:
                raise HomeAssistantError(f"AKUDIKO: {err}") from err
        hass.services.async_register(DOMAIN,name,handle,schema=vol.Schema(schema),
                                     supports_response=SupportsResponse.ONLY if response else SupportsResponse.NONE)
        entry.async_on_unload(lambda: hass.services.async_remove(DOMAIN,name))

    async def issue(call):
        pod, area = call.data["device_id"],call.data["area_id"]
        management.classify_grant(pod,area)
        code=management.auth.issue(pod,area,call.data["duration"])
        await management.status(pod,"Code angefordert")
        return {"code":code,"valid_seconds":120}

    async def redeem(call):
        pod, area = call.data["device_id"],call.data["area_id"]
        management.classify_grant(pod,area)
        try:
            management.auth.redeem(pod,area,call.data["code"])
        except Denied:
            await management.status(pod,"Code abgelehnt")
            raise
        await management.status(pod,"Freigabe aktiv")

    async def revoke(call):
        pod, area=call.data["device_id"],call.data["area_id"]
        management.auth.revoke(pod,area)
        await management.status(pod,"Freigabe beendet")

    async def alert(call):
        return await management.broadcast(call.data["level"])

    async def set_plan(call):
        return fill(hass, entry, call.data["rooms"], call.data["anchors"], call.data.get("floor_loss"), call.data.get("walls"))

    grant={vol.Required("device_id"):str,vol.Required("area_id"):str}
    register("issue_authorization",issue,{**grant,vol.Required("duration",default=5):vol.All(int,vol.Range(min=1,max=15))},True)
    register("redeem_authorization",redeem,{**grant,vol.Required("code"):str})
    register("revoke_authorization",revoke,grant)
    register("set_alert",alert,{vol.Required("level"):vol.In(["Normal","Gelb","Rot"])},True)
    rows=vol.All([dict],vol.Length(max=100))
    walls=vol.All([dict],vol.Length(max=MAX_WALLS))
    register("set_plan",set_plan,{vol.Optional("rooms",default=list):rows,vol.Optional("anchors",default=list):rows,
                                  vol.Optional("walls"):walls,
                                  vol.Optional("floor_loss"):vol.All(vol.Coerce(float),vol.Range(*FLOOR_LOSS_RANGE))},True)
    if management.smoke_active():
        hass.async_create_task(management.broadcast("Rot"))
    await dashboard.async_setup(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    coordinator=entry.runtime_data
    coordinator.active=False
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Nothing about the family stays behind."""
    for store in (battle_store, briefing_store, doorbell_store, message_store, movement_store, reminder_store):
        await store(hass).async_remove()
