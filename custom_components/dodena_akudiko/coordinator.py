"""Home Assistant registry adapter, native touch requests and central actions."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

from homeassistant.core import HomeAssistant, Context, Event, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er

from .const import (
    BEACON_LIST_NAME, BUSY_TIMEOUT, CLIMATE_NOTICE_NAME, CLIMATE_REQUESTS, CONFIRM_VOLUME_NAME, DENIAL_NAME, DOORBELL_NAME,
    MAX_EVENT_AGE, PRESET_REQUESTS, PROFILE_NAME, REQUEST_NAME, THERMOSTAT_CONFIG_NAME, MEASUREMENT_NAME, LOCATION_SCREEN,
    LIGHT_SWITCHES_OPTION, LOCATION_TARGET_NAME, LOCATION_VIEW_NAME, SCREENS, SCREEN_NAME, TRAINING_NAME,
)
from .light_settings import LightSetting
from .policy import Denied, Target, authorize, hvac_mode, number, option, origin_area, temperature, valid_entity_id
from .management import Management
from .private_talk import RESTRICTED
from .refusal import Refusal, refusal

_LOGGER = logging.getLogger(__name__)
ALARM_REQUEST_NAME = "AKUDIKO Beacon Weckanforderung"
# Events of a device that are handled, with their types
EVENTS = {
    REQUEST_NAME: CLIMATE_REQUESTS, ALARM_REQUEST_NAME: {"ring"}, DOORBELL_NAME: {"ring", "test"},
    TRAINING_NAME: {"begin", "end", "compare", "phone"},
}
# Why no lamp of a room was changed
ROOM_LIGHT_REASONS = {
    "light is off": Refusal("Das Licht ist aus.", "AUSGESCHALTET"),
    "no color": Refusal("In diesem Raum kann keine Lampe Farben zeigen.", "KEINE FARBE"),
    "not dimmable": Refusal("In diesem Raum lässt sich keine Lampe dimmen.", "NICHT DIMMBAR"),
}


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


def pod_offers(hass: HomeAssistant, device_id: str, domain: str, original_name: str) -> bool:
    """Whether the firmware offers an entity, even if it has been disabled."""
    entries = er.async_entries_for_device(er.async_get(hass), device_id, include_disabled_entities=True)
    return any(e.platform == "esphome" and e.domain == domain
               and (getattr(e, "original_name_unprefixed", None) or e.original_name) == original_name
               for e in entries)


def pod_is_valid(hass: HomeAssistant, device_id: str) -> bool:
    device = dr.async_get(hass).async_get(device_id)
    return bool(device and pod_entity(hass, device_id, "sensor", PROFILE_NAME)
                and pod_entity(hass, device_id, "event", REQUEST_NAME))


def anchor_is_valid(hass: HomeAssistant, device_id: str) -> bool:
    """Another ESPHome device, e.g. a scale, that measures beacons like a pod."""
    return bool(dr.async_get(hass).async_get(device_id) and not pod_is_valid(hass, device_id)
                and pod_entity(hass, device_id, "text", BEACON_LIST_NAME)
                and pod_entity(hass, device_id, "sensor", MEASUREMENT_NAME))


class Coordinator:
    """Read live registry and options for every command; no cached grants."""

    def __init__(self, hass: HomeAssistant, entry: Any) -> None:
        self.hass = hass
        self.entry = entry
        self.active = True
        self.locks: dict[str, asyncio.Lock] = {}
        self.light_requests: set[str] = set()  # devices whose sentence about light is with the model
        self.last_event: dict[tuple[str, str], datetime] = {}
        self.modes: dict[str, str] = {}  # thermostat -> mode before it was switched off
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

    def verify_station(self, device_id: str) -> None:
        """A pod in its room or a registered further anchor may take part in measurements."""
        if device_id not in self.options.get("anchors", {}):
            self.verify_origin(device_id)
        elif not self.active or not anchor_is_valid(self.hass, device_id):
            raise Denied("not a registered anchor")

    def target(self, entity_id: str) -> Target:
        if not valid_entity_id(entity_id):
            raise Denied("invalid entity ID")
        entity = er.async_get(self.hass).async_get(entity_id)
        state = self.hass.states.get(entity_id)
        if not entity or entity.disabled_by or not state:
            raise Denied("unknown entity")
        device = dr.async_get(self.hass).async_get(entity.device_id) if entity.device_id else None
        # Only groups of lights are expanded, all other nested targets are rejected.
        grouped = any(key in state.attributes for key in ("entity_id", "entity_ids", "members", "group_members"))
        device_area = dr.async_get_effective_area_id(self.hass, device) if device else None
        return Target(entity_id, entity.domain, entity.platform, entity.area_id, device_area,
                      device.id if device else None, state.state not in {"unknown", "unavailable"}, grouped,
                      bool(getattr(entity, "entity_category", None)),
                      self.member_areas(entity_id) if grouped and entity.domain == "light" else frozenset())

    def member_areas(self, entity_id: str, above: frozenset[str] = frozenset()) -> frozenset[str | None]:
        """Areas of all lights in a group, including nested groups. None denies the group."""
        state = self.hass.states.get(entity_id)
        members = state.attributes.get("entity_id") if state else None
        if members is None:
            return frozenset({self.clear_area(entity_id)})
        if entity_id in above or not isinstance(members, (list, tuple, set, frozenset)):
            return frozenset({None})
        blocked = self.options.get("blocked_entities", [])
        areas: set[str | None] = set()
        for member in members:
            if not valid_entity_id(member) or not member.startswith("light.") or member in blocked:
                areas.add(None)
            else:
                areas |= self.member_areas(member, above | {entity_id})
        return frozenset(areas)

    def clear_area(self, entity_id: str) -> str | None:
        """Area of an entity, or None if it is missing or contradicts that of its device."""
        entity = er.async_get(self.hass).async_get(entity_id)
        if not entity:
            return None
        device = dr.async_get(self.hass).async_get(entity.device_id) if entity.device_id else None
        device_area = dr.async_get_effective_area_id(self.hass, device) if device else None
        if entity.area_id and device_area and entity.area_id != device_area:
            return None
        return entity.area_id or device_area

    def require(self, pod_id: str | None, entity_id: str, *, write: bool, local_only: bool = False):
        self.verify_origin(pod_id)
        target = self.target(entity_id)
        if target.device_id in self.options.get("pods", {}):
            raise Denied("AKUDIKO settings are not voice controls")
        if (ranks := RESTRICTED.get(target.platform)) and self.management.private_talk.refusal(pod_id, ranks):
            raise Denied("restricted to certain persons")
        area = target.area or target.device_area
        if not area or not ar.async_get(self.hass).async_get_area(area):
            raise Denied("target area missing")
        authorize(self.options, pod_id, target, write=write, local_only=local_only,
                  temporary_areas=self.management.authorized_areas(pod_id), own_areas=self.management.own_areas(pod_id))
        if not local_only and not self.management.scope.allows(pod_id, entity_id, area):
            raise Denied("not the room of the request")
        if area in self.management.own_areas(pod_id) and area != self.verify_origin(pod_id):
            # The next person must not hear these values in the same talk.
            self.management.private_talk.used.add(pod_id)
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
            if entity_id in self.light_switches:
                items[-1]["used_as"] = "light"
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

    @asynccontextmanager
    async def turn(self, pod_id: str, *, wait: bool):
        """One command per pod at a time.

        A sentence that names several devices arrives as simultaneous commands,
        which are carried out one after another. Overlapping touches are rejected.
        """
        lock = self.locks.setdefault(pod_id, asyncio.Lock())
        if lock.locked() and not wait:
            raise Denied("AKUDIKO busy")
        try:
            async with asyncio.timeout(BUSY_TIMEOUT):
                await lock.acquire()
        except TimeoutError as err:
            raise Denied("AKUDIKO busy") from err
        try:
            yield
        finally:
            lock.release()

    async def command(self, pod_id: str | None, entity_id: str, operation: str,
                      *, value: object = None, direction: int | None = None,
                      local_only: bool = False, context: Context | None = None) -> None:
        self.verify_origin(pod_id)
        assert pod_id is not None
        async with self.turn(pod_id, wait=not local_only):
            state = self.require(pod_id, entity_id, write=True, local_only=local_only)
            domain = state.domain
            data = {"entity_id": entity_id}
            # A heater on a plug must never be taken for a lamp.
            if (operation == "turn_on" and domain in {"switch", "input_boolean"} and pod_id in self.light_requests
                    and entity_id not in self.light_switches):
                raise Denied("no switch for a light")
            if operation in {"turn_on", "turn_off"} and domain in {"light", "switch", "input_boolean"} and value is None:
                service = operation
            elif operation == "set_light" and domain in {"light", "switch"} and isinstance(value, LightSetting):
                if domain == "switch":
                    raise Denied(value.impossible)
                service = "turn_on"
                data |= value.data(state.state == "on", state.attributes)
            elif operation in {"turn_on", "turn_off"} and domain == "climate" and value is None:
                service, on = "set_hvac_mode", operation == "turn_on"
                data["hvac_mode"] = hvac_mode(state.attributes, on, self.modes.get(entity_id))
                if not on and state.state != "off":
                    self.modes[entity_id] = state.state
            elif operation == "select_option" and domain in {"select", "input_select"}:
                service = operation
                data["option"] = option(state.attributes, value)
            elif operation == "set_value" and domain in {"number", "input_number"}:
                service = operation
                data["value"] = number(state.attributes, value)
            elif operation == "set_preset_mode" and domain == "climate":
                if value not in (state.attributes.get("preset_modes") or ()):
                    raise Denied("unknown preset")
                service = operation
                data["preset_mode"] = value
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

    async def room_lights(self, pod_id: str | None, operation: str, room: str | None = None,
                          context: Context | None = None) -> int:
        """Switch all released lights of a room, by default the room of the pod."""
        if operation not in {"turn_on", "turn_off"}:
            raise Denied("unsupported operation")
        area = self.light_area(pod_id, room)
        async with self.turn(pod_id, wait=True):
            count = 0
            for domain in ("light", "switch"):
                lights = [entity_id for entity_id in self.lights(area)
                          if entity_id.startswith(f"{domain}.") and self.permitted(pod_id, entity_id)]
                if lights:
                    # No await between the final permission check and the HA service call.
                    await self.hass.services.async_call(domain, operation, {"entity_id": lights},
                                                        blocking=True, context=context)
                    count += len(lights)
        return count

    def light_area(self, pod_id: str | None, room: str | None) -> str:
        """Room of a request about light; without a name the room of the pod."""
        area = self.verify_origin(pod_id)
        if room is not None:
            area = self.area_by_name(room)
        if not self.management.scope.room_allowed(pod_id, area):
            raise Denied("not the room of the request")
        return area

    async def set_room_lights(self, pod_id: str | None, setting: LightSetting, room: str | None = None,
                              context: Context | None = None) -> str | None:
        """Brightness or color of all released lamps of a room that can do it; otherwise the reason as a sentence."""
        area = self.light_area(pod_id, room)
        reasons = set()
        async with self.turn(pod_id, wait=True):
            lamps = [entity_id for entity_id in self.lights(area) if self.permitted(pod_id, entity_id)]
            if not lamps:
                return self.light_problem(pod_id, room)
            changed = False
            for entity_id in lamps:
                state = self.hass.states.get(entity_id)
                if state is None or not self.permitted(pod_id, entity_id):
                    continue
                try:
                    if state.domain != "light":
                        raise Denied(setting.impossible)
                    data = setting.data(state.state == "on", state.attributes)
                except Denied as err:
                    reasons.add(str(err))
                    continue
                # No await between the final permission check and the HA service call.
                await self.hass.services.async_call("light", "turn_on", {"entity_id": entity_id, **data},
                                                    blocking=True, context=context)
                changed = True
        if changed:
            return None
        # The lamp that could do most decides about the reason.
        return ROOM_LIGHT_REASONS[next((reason for reason in ROOM_LIGHT_REASONS if reason in reasons), "not dimmable")]

    def area_by_name(self, name: str) -> str:
        wanted = name.strip().casefold()
        found = [area.id for area in ar.async_get(self.hass).async_list_areas() if area.name.strip().casefold() == wanted]
        if len(found) != 1:
            raise Denied("unknown room")
        return found[0]

    @property
    def light_switches(self) -> frozenset[str]:
        """Switches that the administrator has named as light."""
        return frozenset(self.options.get(LIGHT_SWITCHES_OPTION, []))

    def lights(self, area: str) -> list[str]:
        """Lamps of a room, also those behind a switch."""
        return self.entities_of("light", area) + [entity_id for entity_id in self.entities_of("switch", area)
                                                  if entity_id in self.light_switches]

    def entities_of(self, domain: str, area: str) -> list[str]:
        """Entities of one type in a room, whether they are released or not."""
        result = []
        for entity in er.async_get(self.hass).entities.values():
            if entity.domain == domain:
                try:
                    target = self.target(entity.entity_id)
                except Denied:
                    continue
                # Display lamps of the devices and other settings are no room light.
                own = target.config_entity or target.device_id in self.options.get("pods", {})
                if not own and (target.area or target.device_area) == area:
                    result.append(entity.entity_id)
        return sorted(result)

    def permitted(self, pod_id: str, entity_id: str) -> bool:
        try:
            self.require(pod_id, entity_id, write=True)
        except Denied:
            return False
        return True

    def pod_problem(self, pod_id: str | None) -> str | None:
        try:
            self.verify_origin(pod_id)
        except Denied:
            return Refusal("Der Bereich dieses AKUDIKO passt nicht zu seinen Einstellungen oder ist nicht freigegeben.",
                           "BEREICH PRÜFEN")
        return None

    def light_problem(self, pod_id: str | None, room: str | None = None) -> str:
        """Why no light of a room can be switched, as a sentence."""
        origin = self.verify_origin(pod_id)
        area = origin if room is None else self.area_by_name(room)
        if area != origin and area not in self.options.get("shared_areas", []):
            return Refusal("Dieser Raum ist für diesen AKUDIKO nicht freigegeben.", "RAUM GESPERRT")
        problems = {}
        for entity_id in self.lights(area):
            try:
                self.require(pod_id, entity_id, write=True)
            except Denied as err:
                problems[entity_id] = str(err)
        if not problems:
            return Refusal("In diesem Raum gibt es kein Licht.", "KEIN LICHT")
        _LOGGER.warning("No switchable light in this room: %s", problems)
        first = next(iter(problems))
        sentence = refusal(self.hass.states.get(first).name, problems[first])
        others = len(problems) - 1
        more = (f" Bei {others} weiteren Lampen gibt es ebenfalls ein Problem." if others > 1 else
                " Bei einer weiteren Lampe gibt es ebenfalls ein Problem." if others else "")
        return Refusal(sentence + more, sentence.notice)

    def surroundings(self, pod_id: str | None) -> tuple[str | None, bool]:
        """Room of the requesting pod and whether it can confirm with a tone."""
        try:
            area = ar.async_get(self.hass).async_get_area(self.verify_origin(pod_id))
        except Denied:
            return None, False
        return area.name, pod_offers(self.hass, pod_id, "number", CONFIRM_VOLUME_NAME)

    async def show_screen(self, pod_id: str | None, screen: object, own: bool = False,
                          person: str | None = None) -> None:
        """Open a page on the display of the requesting pod only."""
        if screen not in SCREENS or (own or person) and screen != LOCATION_SCREEN:
            raise Denied("unknown page")
        if own or person:
            self.verify_origin(pod_id)
            location = self.management.location
            # Without reception the page opens with the beacon shown last.
            beacon = location.beacon_of(pod_id, person) if person else location.nearest(pod_id)
            if person and beacon is None:
                raise Denied("unknown person")
            if beacon:
                await self.management.set_pod_entity(pod_id, "number", LOCATION_TARGET_NAME, "set_value",
                                                     value=location.released().index(beacon))
        await self.management.set_pod_entity(pod_id, "select", SCREEN_NAME, "select_option", option=screen)

    def own_location(self, pod_id: str | None) -> dict:
        """Name and room of the person whose beacon is closest to the requesting pod."""
        self.verify_origin(pod_id)
        location = self.management.location
        beacon = location.nearest(pod_id)
        if beacon is None:
            return {"result": "no beacon received"}
        place = location.place(beacon)
        return {"name": self.management.presence.person_name(beacon) or beacon,
                "room": location.area_name(place.area) if place.area else None, "deck": place.deck,
                "unsure": place.unsure}

    def person_location(self, pod_id: str | None, name: str) -> dict:
        """Room of a person whose beacon is received, otherwise home or the current zone."""
        self.verify_origin(pod_id)
        location, presence = self.management.location, self.management.presence
        beacon = location.beacon_of(pod_id, name)
        if beacon is None:
            return {"result": "unknown person", "known": location.persons(pod_id)}
        result = {"name": presence.person_name(beacon) or beacon}
        if self.management.anchors.fresh(beacon):
            place = location.place(beacon)
            if place.area and (room := location.area_name(place.area)):
                return {**result, "room": room, "deck": place.deck, "unsure": place.unsure}
            return {**result, "place": "zuhause"}
        return {**result, "place": presence.whereabouts(beacon)}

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

    async def touch(self, pod_id: str, request: str, context: Context) -> None:
        """Change the thermostat of the pod's own room."""
        try:
            self.verify_origin(pod_id)
            # The assignment is made at the pod; area and release still apply.
            thermostat = self.management.state(pod_id, "text", THERMOSTAT_CONFIG_NAME)
            if request in {"turn_on", "turn_off"}:
                await self.command(pod_id, thermostat, request, local_only=True, context=context)
            elif request in PRESET_REQUESTS:
                state = self.hass.states.get(thermostat)
                presets = (state.attributes.get("preset_modes") if state else None) or []
                if PRESET_REQUESTS[request] >= len(presets):
                    raise Denied("unknown preset")
                await self.command(pod_id, thermostat, "set_preset_mode", value=presets[PRESET_REQUESTS[request]],
                                   local_only=True, context=context)
            else:
                await self.command(pod_id, thermostat, "set_temperature", direction=1 if request == "increase" else -1,
                                   local_only=True, context=context)
        except (Denied, HomeAssistantError, TimeoutError) as err:
            _LOGGER.warning("Thermostat request of an AKUDIKO rejected: %s", err or type(err).__name__)
            await self.climate_notice(pod_id, self.management.thermostats.notice(err))

    async def climate_notice(self, pod_id: str, notice: str) -> None:
        """Tell the device at once why nothing changed; it shows the text and plays the denial tone."""
        try:
            await self.management.set_pod_entity(pod_id, "text", CLIMATE_NOTICE_NAME, "set_value", value=notice)
        except (Denied, HomeAssistantError, TimeoutError):
            # Older firmware plays the tone after its own timeout.
            _LOGGER.debug("AKUDIKO does not offer the climate notice")

    @callback
    def measured(self, device_id: str, state) -> None:
        self.management.record_station(device_id, state)
        self.management.presence.update()
        self.hass.async_create_task(self.management.location.update())

    @callback
    def state_changed(self, event: Event) -> None:
        if not self.active:
            return
        new = event.data.get("new_state")
        old = event.data.get("old_state")
        if new is None:
            return
        self.management.personal_reminders.state_changed(new)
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
        original_name = getattr(entity, "original_name_unprefixed", None) or entity.original_name
        if pod_id in self.options.get("anchors", {}):
            if new.domain == "sensor" and original_name == MEASUREMENT_NAME:
                self.measured(pod_id, new)
            return
        if pod_id not in self.options.get("pods", {}):
            if (original_name == LOCATION_VIEW_NAME and new.state not in {"", "unknown", "unavailable"}
                    and pod_is_valid(self.hass, pod_id)):
                self.hass.async_create_task(self.management.location.explain(pod_id))
            return
        if new.domain == "sensor" and original_name == MEASUREMENT_NAME:
            self.measured(pod_id, new)
            return
        if new.domain == "sensor" and original_name == LOCATION_VIEW_NAME:
            self.hass.async_create_task(self.management.location.update())
            return
        beacon_request = original_name == ALARM_REQUEST_NAME
        training_request = original_name == TRAINING_NAME
        if new.domain != "event" or original_name not in EVENTS or old.state == new.state:
            return
        if pod_entity(self.hass, pod_id, "event", original_name) != new.entity_id:
            return
        if old.state == "unavailable":
            return
        event_type = new.attributes.get("event_type")
        if event_type not in EVENTS[original_name]:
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
        elif original_name == DOORBELL_NAME:
            self.hass.async_create_task(self.management.doorbell.ring(pod_id, event_type == "test"))
        elif training_request and event_type == "compare":
            self.hass.async_create_task(self.management.filter_comparison.begin(pod_id))
        elif training_request and event_type == "phone":
            self.hass.async_create_task(self.management.phones.begin(pod_id))
        elif training_request:
            self.management.filter_comparison.end(pod_id)
            self.hass.async_create_task(self.management.wake_word.training(pod_id, event_type == "begin"))
        else:
            self.hass.async_create_task(self.touch(pod_id, event_type, event.context))
