"""Two dashboard cards: state of all devices and location of the beacons.

The browser receives prepared data only. Locations are sent to administrators
and to the users selected in the options; this is checked for every request.
"""
from pathlib import Path

import probatio as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util

from .alarms import ALARMS, next_ring
from .building import MAIN, outer_edges, part_of, rectangles
from .const import DOMAIN, LOCATION_USERS_OPTION, VERSION
from .location import DECKS, outline, within
from .policy import Denied

FOLDER = Path(__file__).parent / "frontend"
URL = f"/{DOMAIN}/frontend"
SCRIPT = f"{URL}/akudiko-cards.js?v={VERSION}"
LOW_BATTERY = 20
STATUS, LOCATION = f"{DOMAIN}/status", f"{DOMAIN}/location"


async def async_setup(hass: HomeAssistant, entry) -> None:
    websocket_api.async_register_command(hass, status_command)
    websocket_api.async_register_command(hass, location_command)
    if "frontend" not in hass.config.components:
        return
    from homeassistant.components import frontend
    from homeassistant.components.http import StaticPathConfig
    # The path stays registered when the integration is reloaded.
    if not hass.data.get(URL):
        hass.data[URL] = True
        await hass.http.async_register_static_paths([StaticPathConfig(URL, str(FOLDER), False)])
    frontend.add_extra_js_url(hass, SCRIPT)
    entry.async_on_unload(lambda: frontend.remove_extra_js_url(hass, SCRIPT))


def loaded(hass: HomeAssistant):
    """Coordinator of the running integration."""
    return next((entry.runtime_data for entry in hass.config_entries.async_loaded_entries(DOMAIN)), None)


@websocket_api.websocket_command({vol.Required("type"): STATUS})
@callback
def status_command(hass, connection, message) -> None:
    coordinator = loaded(hass)
    connection.send_result(message["id"], {"devices": Overview(coordinator).devices() if coordinator else []})


@websocket_api.websocket_command({vol.Required("type"): LOCATION})
@callback
def location_command(hass, connection, message) -> None:
    coordinator, user = loaded(hass), connection.user
    if coordinator is None or not (user.is_admin or user.id in coordinator.options.get(LOCATION_USERS_OPTION, [])):
        connection.send_error(message["id"], websocket_api.ERR_UNAUTHORIZED, "Location not released")
        return
    connection.send_result(message["id"], house(coordinator.management))


def number(text) -> tuple[int, ...]:
    """Version as numbers, to compare two of them."""
    return tuple(int(part) for part in text.split(".")) if text.replace(".", "").isdigit() else ()


class Overview:
    def __init__(self, coordinator) -> None:
        self.c = coordinator
        self.m = coordinator.management

    def devices(self) -> list[dict]:
        options = self.c.options
        result = [self.device(device_id, config, True) for device_id, config in options.get("pods", {}).items()]
        result += [self.device(device_id, config, False) for device_id, config in options.get("anchors", {}).items()]
        known = set()
        for device in result:
            # The second device of a room, as in the list of the anchors.
            if device["akudiko"] and device["name"] in known:
                device["name"] += " 2"
            known.add(device["name"])
        newest = max((number(d["version"]) for d in result if d["akudiko"]), default=())
        for device in result:
            device["update"] = bool(device["akudiko"] and number(device["version"]) and number(device["version"]) < newest)
        return sorted(result, key=lambda d: (not d["akudiko"], d["name"].casefold()))

    def device(self, device_id, config, akudiko) -> dict:
        device = dr.async_get(self.c.hass).async_get(device_id)
        area = ar.async_get(self.c.hass).async_get_area(config.get("area") or "")
        name = area.name if area else (device.name_by_user or device.name or "") if device else ""
        battery, wifi = self.value(device_id, "Akku Ladestand"), self.value(device_id, "WLAN Signal")
        since = None if self.online(device_id) else self.offline_since(device_id)
        return {
            "id": device_id, "name": name or "?", "akudiko": akudiko,
            "online": self.online(device_id), "since": since,
            # ESPHome reports "project version (ESPHome version)".
            "version": (device.sw_version or "").split(" ")[0] if device else "",
            "battery": battery, "low": battery is not None and battery <= LOW_BATTERY, "wifi": wifi,
            "private": self.m.state(device_id, "switch", "Private Mode") == "on",
            "night": self.m.state(device_id, "switch", "Night Mode") == "on",
            "alert": self.m.state(device_id, "select", "AKUDIKO Alarmstufe") if akudiko else "",
            "alarm": self.next_alarm(device_id) if akudiko else None,
        }

    def states(self, device_id) -> list:
        registry = er.async_get(self.c.hass)
        return [state for entity in er.async_entries_for_device(registry, device_id) if entity.platform == "esphome"
                and (state := self.c.hass.states.get(entity.entity_id))]

    def online(self, device_id) -> bool:
        return any(state.state != "unavailable" for state in self.states(device_id))

    def offline_since(self, device_id) -> str | None:
        times = [state.last_changed for state in self.states(device_id)]
        return max(times).isoformat() if times else None

    def value(self, device_id, name) -> int | None:
        try:
            return round(float(self.m.state(device_id, "sensor", name)))
        except (ValueError, OverflowError):
            return None

    def next_alarm(self, device_id) -> str | None:
        """Time of the alarm that rings next, with the weekday if it is not within a day."""
        now, rings = dt_util.now(), []
        for slot in self.m.alarms.active(device_id):
            _, minute, days = ALARMS[slot]
            try:
                time, weekdays = self.m.alarms.number(device_id, minute), self.m.alarms.number(device_id, days)
            except Denied:
                continue
            wait, day = next_ring(time, weekdays, now.weekday(), now.hour * 60 + now.minute)
            rings.append((wait, day, time))
        if not rings:
            return None
        wait, day, time = min(rings)
        label = f"{time // 60:02d}:{time % 60:02d}"
        return label if wait < 1440 else f"{('Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So')[day]} {label}"


def house(management) -> dict:
    """Rooms, anchors and released beacons; positions as shares of the house from 0 to 1."""
    location, options = management.location, management.c.options
    rooms = options.get("rooms", {})
    anchors, drawn_rooms = within(MAIN, location.anchors(), rooms)
    frame = outline(anchors, drawn_rooms)

    def share(x, y) -> dict:
        return {"x": round((x - frame.x) / frame.width, 3), "y": round((y - frame.y) / frame.depth, 3)}

    def drawn(room) -> dict:
        """Areas and outer lines of a room; both are empty in another part of the building."""
        corners = [(share(shape["x"], shape["y"]), share(shape["x"] + shape["width"], shape["y"] + shape["depth"]))
                   for shape in rectangles(room)] if frame and part_of(room) == MAIN else []
        shapes = [(lower["x"], lower["y"], upper["x"], upper["y"]) for lower, upper in corners]
        return {"shapes": sorted(shapes, key=lambda shape: (shape[0] - shape[2]) * (shape[3] - shape[1])), "edges": outer_edges(shapes)}

    def beacon(label) -> dict:
        place, now = location.place(label), management.anchors.clock()
        last = None if place.levels else management.presence.last(label)
        result = {"name": management.presence.person_name(label) or label, "deck": place.deck,
                  "room": location.area_name(place.area) if place.area else "", "unsure": place.unsure,
                  "age": round(now - max((s.received for s in place.samples.values()), default=now)),
                  "range": round(min(place.ranges.values()), 1) if place.ranges else None,
                  "last": {"room": location.area_name(last.area) if last.area else "", "deck": last.deck,
                           "age": round(now - last.at)} if last else None,
                  "away": not place.levels and last is None and management.presence.at_home(label) is False,
                  "part": place.part, "received": bool(place.levels), "measured": place.fix.kind == 2, "error": round(place.fix.error, 1)}
        if not (place.fix.kind and frame and place.part == MAIN):
            return result
        return result | share(place.fix.x, place.fix.y) | {"anchors": [number for number, anchor in enumerate(placed) if anchor.id in place.used],
                                                                "badges": [{"deck": deck, **share(x, y)} for deck, x, y in place.badges]}

    placed = [anchor for anchor in anchors if frame and anchor.x is not None]
    shown = sorted(set(location.visible(location.released()).values()))
    return {
        "decks": list(DECKS), "width": round(frame.width, 1) if frame else 0, "depth": round(frame.depth, 1) if frame else 0,
        "rooms": [{"name": location.area_name(area), "deck": room["deck"], "part": part_of(room), **drawn(room)}
                  for area, room in rooms.items()],
        "anchors": [{"name": location.area_name(a.area), "deck": a.deck, **share(a.x, a.y)} for a in placed],
        "beacons": [beacon(label) for label in shown],
    }
