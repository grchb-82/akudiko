"""Home Assistant registry adapter, native touch requests and central actions."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from homeassistant.core import HomeAssistant, Context, Event, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er

from .const import (
    APPLY_NAME, DENIAL_NAME, MAX_EVENT_AGE, PROFILE_NAME, REQUEST_NAME,
    SENSOR_CONFIG_NAME, THERMOSTAT_CONFIG_NAME, MEASUREMENT_NAME,
    LOCATION_VIEW_NAME, SCREENS, SCREEN_NAME,
)
from .policy import Denied, Target, authorize, number, option, origin_area, temperature, valid_entity_id
from .management import Management

_LOGGER = logging.getLogger(__name__)


def pod_entity(hass: HomeAssistant, device_id: str, domain: str, original_name: str) -> str | None:
    """Resolve stable device-scoped ESPHome identity, never an entity-id suffix."""
    registry = er.async_get(hass)
    matches = [
        e.entity_id for e in er.async_entries_for_device(registry, device_id)
        if e.platform == "esphome" and e.domain == domain
        and (getattr(e, "original_name_unprefixed", None) or e.original_name) == original_name
        and not e.disabled_by
    ]
    return matches[0] if len(matches) == 1 else None


def pod_is_valid(hass: HomeAssistant, device_id: str) -> bool:
    device = dr.async_get(hass).async_get(device_id)
    return bool(device and pod_entity(hass, device_id, "sensor", PROFILE_NAME)
                and pod_entity(hass, device_id, "event", REQUEST_NAME))


class Coordinator:
    """Read live registry and options for every command; no cached grants."""

    def __init__(self, hass: HomeAssistant, entry: Any) -> None:
        self.hass = hass
        self.entry = entry
        self.active = True
        self.locks: dict[str, asyncio.Lock] = {}
        self.last_event: dict[tuple[str, str], datetime] = {}
        self.management = Management(self)

    @property
    def options(self) -> dict:
        return dict(self.entry.options)

    def verify_origin(self, device_id: str | None) -> str:
        if not self.active:
            raise Denied("integration unloaded")
        area = origin_area(self.options, device_id)
        if not device_id or not pod_is_valid(self.hass, device_id):
            raise Denied("not a registered AKUDIKO device")
        device = dr.async_get(self.hass).async_get(device_id)
        if not device or device.area_id != area or not ar.async_get(self.hass).async_get_area(area):
            raise Denied("origin area mismatched")
        return area

    def target(self, entity_id: str) -> Target:
        if not valid_entity_id(entity_id):
            raise Denied("invalid entity ID")
        entity = er.async_get(self.hass).async_get(entity_id)
        state = self.hass.states.get(entity_id)
        if not entity or entity.disabled_by or not state:
            raise Denied("unknown entity")
        device = dr.async_get(self.hass).async_get(entity.device_id) if entity.device_id else None
        # Reject nested group/member/target metadata rather than expanding it.
        grouped = any(key in state.attributes for key in ("entity_id", "entity_ids", "members", "group_members"))
        device_area = device.area_id if device else None
        return Target(entity_id, entity.domain, entity.platform, entity.area_id, device_area,
                      device.id if device else None, state.state not in {"unknown", "unavailable"}, grouped,
                      bool(getattr(entity, "entity_category", None)))

    def require(self, pod_id: str | None, entity_id: str, *, write: bool, local_only: bool = False):
        self.verify_origin(pod_id)
        target = self.target(entity_id)
        if target.device_id in self.options.get("pods", {}):
            raise Denied("pod management endpoints are not voice controls")
        area = target.area or target.device_area
        if not area or not ar.async_get(self.hass).async_get_area(area):
            raise Denied("target area missing")
        authorize(self.options, pod_id, target, write=write, local_only=local_only,
                  temporary_areas=self.management.authorized_areas(pod_id))
        return self.hass.states.get(entity_id)

    def list_entities(self, pod_id: str | None) -> list[dict]:
        self.verify_origin(pod_id)
        items = []
        for entity_id in sorted({e.entity_id for e in er.async_get(self.hass).entities.values()}):
            try:
                state = self.require(pod_id, entity_id, write=False)
            except Denied:
                continue
            target = self.target(entity_id)
            area = ar.async_get(self.hass).async_get_area(target.area or target.device_area)
            items.append({"entity_id": entity_id, "name": state.name,
                          "area": area.name, "state": state.state})
        return items

    def get_state(self, pod_id: str | None, entity_id: str) -> dict:
        state = self.require(pod_id, entity_id, write=False)
        # Do not expose arbitrary attributes or nested entity membership.
        result = {"entity_id": entity_id, "state": state.state}
        for key in ("temperature", "current_temperature", "unit_of_measurement", "brightness",
                    "options", "min", "max", "step"):
            if key in state.attributes:
                result[key] = state.attributes[key]
        return result

    async def command(self, pod_id: str | None, entity_id: str, operation: str,
                      *, value: object = None, direction: int | None = None,
                      local_only: bool = False, context: Context | None = None) -> None:
        self.verify_origin(pod_id)
        assert pod_id is not None
        lock = self.locks.setdefault(pod_id, asyncio.Lock())
        # Reject overlapping requests; do not queue old commands.
        if lock.locked():
            raise Denied("pod busy")
        async with lock:
            state = self.require(pod_id, entity_id, write=True, local_only=local_only)
            domain = state.domain
            data = {"entity_id": entity_id}
            if operation in {"turn_on", "turn_off"} and domain in {"light", "switch", "input_boolean"} and value is None:
                service = operation
            elif operation == "select_option" and domain in {"select", "input_select"}:
                service = operation
                data["option"] = option(state.attributes, value)
            elif operation == "set_value" and domain in {"number", "input_number"}:
                service = operation
                data["value"] = number(state.attributes, value)
            elif operation == "set_temperature" and domain == "climate":
                # Refuse non-Celsius installations; firmware displays Celsius.
                if self.hass.config.units.temperature_unit != "°C":
                    raise Denied("Celsius required")
                service = "set_temperature"
                data["temperature"] = temperature(state.attributes, state.state, value=value, direction=direction)
            else:
                raise Denied("unsupported operation")
            # No await between the final permission check and the HA service call.
            await self.hass.services.async_call(domain, service, data, blocking=True, context=context)

    async def show_screen(self, pod_id: str | None, screen: object) -> None:
        """Open a page on the display of the requesting pod only."""
        if screen not in SCREENS:
            raise Denied("unknown page")
        await self.management.set_pod_entity(pod_id, "select", SCREEN_NAME, "select_option", option=screen)

    async def deny_voice(self, pod_id: str | None, context: Context | None) -> None:
        # Feedback must never address any other pod. Even an unclassified but
        # genuine pod can receive its own denial tone.
        if not self.active or not pod_id or not pod_is_valid(self.hass, pod_id):
            return
        entity = pod_entity(self.hass, pod_id, "button", DENIAL_NAME)
        if entity:
            try:
                await self.hass.services.async_call("button", "press", {"entity_id": entity},
                                                    blocking=True, context=context)
            except HomeAssistantError:
                _LOGGER.debug("Could not deliver denial tone to requesting pod")

    async def touch(self, pod_id: str, direction: int, context: Context) -> None:
        try:
            self.verify_origin(pod_id)
            thermostat = self.options["pods"][pod_id].get("thermostat", "")
            field = pod_entity(self.hass, pod_id, "text", THERMOSTAT_CONFIG_NAME)
            state = self.hass.states.get(field) if field else None
            if not thermostat or not state or state.state != thermostat:
                raise Denied("thermostat mapping not synchronised")
            await self.command(pod_id, thermostat, "set_temperature", direction=direction,
                               local_only=True, context=context)
        except (Denied, HomeAssistantError):
            # Firmware's confirmation timeout produces the existing denial tone.
            _LOGGER.debug("AKUDIKO local temperature request rejected")

    @callback
    def state_changed(self, event: Event) -> None:
        if not self.active:
            return
        new = event.data.get("new_state")
        old = event.data.get("old_state")
        if new is None:
            return
        if new.entity_id in self.options.get("smoke_sources", []) and new.domain=="binary_sensor":
            if new.state=="on" and (old is None or old.state!="on") and new.attributes.get("device_class")=="smoke":
                self.hass.async_create_task(self.management.broadcast("Rot"))
            return
        if old is None or new.domain not in {"event", "sensor"}:
            return
        entity = er.async_get(self.hass).async_get(new.entity_id)
        if not entity or not entity.device_id or entity.platform != "esphome" or entity.disabled_by:
            return
        pod_id = entity.device_id
        if pod_id not in self.options.get("pods", {}):
            return
        original_name = getattr(entity, "original_name_unprefixed", None) or entity.original_name
        if new.domain == "sensor" and original_name == MEASUREMENT_NAME:
            self.management.record_pod(pod_id, new)
            self.management.presence.update()
            self.hass.async_create_task(self.management.location.update())
            return
        if new.domain == "sensor" and original_name == LOCATION_VIEW_NAME:
            self.hass.async_create_task(self.management.location.update())
            return
        beacon_request = original_name == "AKUDIKO Beacon Weckanforderung"
        if new.domain != "event" or original_name not in {REQUEST_NAME, "AKUDIKO Beacon Weckanforderung"} or old.state == new.state:
            return
        if pod_entity(self.hass, pod_id, "event", original_name) != new.entity_id:
            return
        if old.state == "unavailable":
            return
        event_type = new.attributes.get("event_type")
        if event_type not in ({"ring"} if beacon_request else {"increase", "decrease"}):
            return
        try:
            stamp = datetime.fromisoformat(new.state.replace("Z", "+00:00"))
            age = (datetime.now(timezone.utc) - stamp).total_seconds()
        except (ValueError, TypeError):
            return
        key = (pod_id, original_name)
        last = self.last_event.get(key)
        if not 0 <= age <= MAX_EVENT_AGE or (last and (stamp - last).total_seconds() < 1):
            return
        self.last_event[key] = stamp
        if beacon_request:
            self.hass.async_create_task(self.management.route_alarm(pod_id, stamp))
        else:
            self.hass.async_create_task(self.touch(pod_id, 1 if event_type == "increase" else -1, event.context))

    async def sync_room_sources(self, pod_id: str, context: Context) -> None:
        """Explicit admin action: copy central configuration and request restart."""
        self.verify_origin(pod_id)
        pod = self.options["pods"][pod_id]
        assignments = [(SENSOR_CONFIG_NAME, pod.get("sensor", "")),
                       (THERMOSTAT_CONFIG_NAME, pod.get("thermostat", ""))]
        fields = []
        for name, value in assignments:
            if value:
                source = self.require(pod_id, value, write=name == THERMOSTAT_CONFIG_NAME, local_only=True)
                if name == SENSOR_CONFIG_NAME and (source.attributes.get("device_class") != "temperature"
                                                  or source.attributes.get("unit_of_measurement") != "°C"):
                    raise Denied("temperature sensor must report degrees Celsius")
            field = pod_entity(self.hass, pod_id, "text", name)
            field_state = self.hass.states.get(field) if field else None
            if not field_state or field_state.state == "unavailable":
                raise Denied("pod configuration unavailable")
            fields.append((field, value, field_state.state))
        button = pod_entity(self.hass, pod_id, "button", APPLY_NAME)
        if not button or not self.hass.states.get(button):
            raise Denied("pod apply button unavailable")
        if all(value == current for _, value, current in fields):
            return
        for field, value, current in fields:
            self.verify_origin(pod_id)
            if self.options["pods"][pod_id] != pod:
                raise Denied("configuration changed during synchronisation")
            if value != current:
                await self.hass.services.async_call("text", "set_value", {"entity_id": field, "value": value},
                                                    blocking=True, context=context)
        # ESPHome reports optimistic state asynchronously; confirm before restart.
        for _ in range(20):
            if all((s := self.hass.states.get(field)) and s.state == value for field, value, _ in fields):
                self.verify_origin(pod_id)
                if self.options["pods"][pod_id] != pod:
                    raise Denied("configuration changed during synchronisation")
                await self.hass.services.async_call("button", "press", {"entity_id": button},
                                                    blocking=True, context=context)
                return
            await asyncio.sleep(0.25)
        raise Denied("pod did not confirm the configuration")
