"""Administrator configuration: global room rules, explicit devices and anchors."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import probatio as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er, selector

from .const import DOMAIN, READ_DOMAINS
from .coordinator import pod_is_valid
from .policy import Denied, valid_coordinates, entity_enabled


def choices(items: list[tuple[str, str]], *, multiple: bool = False):
    return selector.SelectSelector(selector.SelectSelectorConfig(
        options=[{"value": value, "label": label} for value, label in items],
        multiple=multiple, mode=selector.SelectSelectorMode.DROPDOWN,
    ))


def areas(hass):
    return sorted(((a.id, a.name) for a in ar.async_get(hass).async_list_areas()), key=lambda pair: pair[1].casefold())


def pods(hass):
    return sorted(((d.id, d.name_by_user or d.name or d.id)
                   for d in dr.async_get(hass).devices.values() if pod_is_valid(hass, d.id)),
                  key=lambda pair: pair[1].casefold())


def entity_selector(domains, *, multiple=False, temperature_only=False):
    config = {"domain": list(domains), "multiple": multiple}
    if temperature_only:
        config["device_class"] = ["temperature"]
    return selector.EntitySelector(selector.EntitySelectorConfig(**config))


class AkudikoConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is not None:
            return self.async_create_entry(title="DODENA AKUDIKO", data={}, options={
                "private_areas": [], "shared_areas": [], "allowed_entities": [], "pods": {},
            })
        return self.async_show_form(step_id="user", data_schema=vol.Schema({}))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return AkudikoOptionsFlow()


class AkudikoOptionsFlow(config_entries.OptionsFlow):
    @property
    def current(self):
        return deepcopy(dict(self.config_entry.options))

    async def async_step_init(self, user_input=None):
        return self.async_show_menu(step_id="init", menu_options=["areas", "entities", "pod", "remove"])

    async def async_step_areas(self, user_input=None):
        options, errors = self.current, {}
        available = areas(self.hass)
        valid = {value for value, _ in available}
        if user_input is not None:
            shared = set(user_input.get("shared_areas", []))
            private = set(user_input.get("private_areas", []))
            if shared & private or not (shared | private) <= valid:
                errors["base"] = "area_overlap"
            else:
                options.update(shared_areas=sorted(shared), private_areas=sorted(private))
                return self.async_create_entry(title="", data=options)
        return self.async_show_form(step_id="areas", errors=errors, data_schema=vol.Schema({
            vol.Optional("shared_areas", default=[a for a in options.get("shared_areas", []) if a in valid]):
                choices(available, multiple=True),
            vol.Optional("private_areas", default=[a for a in options.get("private_areas", []) if a in valid]):
                choices(available, multiple=True),
        }))

    async def async_step_entities(self, user_input=None):
        options = self.current
        if user_input is not None:
            ids = user_input.get("allowed_entities", [])
            blocked = user_input.get("blocked_entities", [])
            domains = user_input.get("automatic_domains", [])
            registry = er.async_get(self.hass)
            if all((e := registry.async_get(i)) and e.domain in READ_DOMAINS for i in ids + blocked) and set(domains) <= READ_DOMAINS:
                options["allowed_entities"] = sorted(set(ids))
                options["blocked_entities"] = sorted(set(blocked))
                options["automatic_domains"] = sorted(set(domains))
                return self.async_create_entry(title="", data=options)
            errors = {"base": "invalid_entity"}
        else:
            errors = {}
        return self.async_show_form(step_id="entities", errors=errors, data_schema=vol.Schema({
            vol.Optional("automatic_domains", default=options.get("automatic_domains", [])):
                choices([(d, d) for d in sorted(READ_DOMAINS)], multiple=True),
            vol.Optional("blocked_entities", default=options.get("blocked_entities", [])):
                entity_selector(sorted(READ_DOMAINS), multiple=True),
            vol.Optional("allowed_entities", default=options.get("allowed_entities", [])):
                entity_selector(sorted(READ_DOMAINS), multiple=True),
        }))

    async def async_step_pod(self, user_input=None):
        available = pods(self.hass)
        if not available:
            return self.async_abort(reason="no_pods")
        if user_input is not None:
            device_id = user_input["device_id"]
            if pod_is_valid(self.hass, device_id):
                self._pod_id = device_id
                return await self.async_step_pod_details()
        return self.async_show_form(step_id="pod", data_schema=vol.Schema({
            vol.Required("device_id"): choices(available),
        }))

    async def async_step_pod_details(self, user_input=None):
        options, errors = self.current, {}
        pod_id = self._pod_id
        existing = options.get("pods", {}).get(pod_id, {})
        device = dr.async_get(self.hass).async_get(pod_id)
        if not device or not pod_is_valid(self.hass, pod_id):
            return self.async_abort(reason="no_pods")
        classified = (set(options.get("shared_areas", [])) | set(options.get("private_areas", []))) - (
            set(options.get("shared_areas", [])) & set(options.get("private_areas", [])))
        available = [(value, label) for value, label in areas(self.hass) if value in classified]
        if not available:
            return self.async_abort(reason="no_areas")
        if user_input is not None:
            area = user_input["area"]
            sensor = user_input.get("sensor") or ""
            thermostat = user_input.get("thermostat") or ""
            try:
                if area not in classified or device.area_id != area or area not in {v for v, _ in available}:
                    raise Denied("area")
                if any(k != pod_id and p.get("area") == area for k, p in options.get("pods", {}).items()):
                    raise Denied("duplicate_area")
                registry = er.async_get(self.hass)
                for entity_id, domain in ((sensor, "sensor"), (thermostat, "climate")):
                    if not entity_id:
                        continue
                    e = registry.async_get(entity_id)
                    d = dr.async_get(self.hass).async_get(e.device_id) if e and e.device_id else None
                    if (not e or e.domain != domain or not d
                            or (e.area_id or d.area_id) != area
                            or (e.area_id and d.area_id and e.area_id != d.area_id)
                            or not entity_enabled(options, entity_id, domain)):
                        raise Denied("invalid_entity")
                    if domain == "sensor":
                        state = self.hass.states.get(entity_id)
                        if state and (state.attributes.get("device_class") != "temperature"
                                      or state.attributes.get("unit_of_measurement") != "°C"):
                            raise Denied("invalid_entity")
                geometry = valid_coordinates(user_input["coordinates_known"], user_input["x"],
                                             user_input["y"], user_input["z"], user_input["rssi_offset"])
                options.setdefault("pods", {})[pod_id] = {
                    "area": area, "sensor": sensor, "thermostat": thermostat, **geometry,
                }
                return self.async_create_entry(title="", data=options)
            except Denied as err:
                errors["base"] = str(err) if str(err) in {"area", "duplicate_area", "invalid_entity"} else "coordinates"
        coord = existing.get("coordinates") or [0.0, 0.0, 0.0]
        area_default = existing.get("area") or device.area_id
        area_field = vol.Required("area", default=area_default) if area_default in {v for v, _ in available} else vol.Required("area")
        schema = {
            area_field: choices(available),
            vol.Required("coordinates_known", default=bool(existing.get("coordinates"))): bool,
            vol.Required("x", default=coord[0]): vol.Coerce(float),
            vol.Required("y", default=coord[1]): vol.Coerce(float),
            vol.Required("z", default=coord[2]): vol.Coerce(float),
            vol.Required("rssi_offset", default=existing.get("rssi_offset", 0.0)): vol.Coerce(float),
        }
        # A nullable selector is optional. Suggested values (not schema
        # defaults) make clearing an assignment possible in the frontend.
        schema[vol.Optional("sensor")] = entity_selector(["sensor"], temperature_only=True)
        schema[vol.Optional("thermostat")] = entity_selector(["climate"])
        suggested = {k: existing[k] for k in ("sensor", "thermostat") if existing.get(k)}
        return self.async_show_form(step_id="pod_details", errors=errors,
            data_schema=self.add_suggested_values_to_schema(vol.Schema(schema), suggested))

    async def async_step_remove(self, user_input=None):
        options = self.current
        assigned = options.get("pods", {})
        if not assigned:
            return self.async_abort(reason="no_registered_pods")
        if user_input is not None:
            assigned.pop(user_input["device_id"], None)
            return self.async_create_entry(title="", data=options)
        labels = dict(pods(self.hass))
        return self.async_show_form(step_id="remove", data_schema=vol.Schema({
            vol.Required("device_id"): choices([(p, labels.get(p, p)) for p in assigned]),
        }))
