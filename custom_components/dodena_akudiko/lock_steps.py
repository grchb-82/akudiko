"""Options for the locks and gates that the captain and Number One can move by voice."""
import probatio as vol
from homeassistant.helpers import selector

from .const import LOCKS_OPTION, SECURED_COVERS
from .locks import secured

OTHER_SERVICES = {"send_message", "notify", "persistent_notification"}      # these reach no phone


class LockSteps:
    """Part of the options flow."""

    def notify_targets(self) -> list[dict]:
        """Entities and older actions that send a message."""
        entities = {state.entity_id: state.name for state in self.hass.states.async_all("notify")}
        actions = {f"notify.{name}": name.replace("_", " ") for name in self.hass.services.async_services().get("notify", {})
                   if name not in OTHER_SERVICES and f"notify.{name}" not in entities}
        return [{"value": target, "label": label} for target, label in sorted((entities | actions).items(), key=lambda pair: pair[1].casefold())]

    async def async_step_locks(self, user_input=None):
        options, errors, targets = self.current, {}, self.notify_targets()
        if user_input is not None:
            chosen = sorted(set(user_input.get("entities", [])))
            if not all((state := self.hass.states.get(entity_id)) and secured(state) for entity_id in chosen):
                errors["entities"] = "lock_invalid"
            else:
                options[LOCKS_OPTION] = {"entities": chosen, "notify": sorted(set(user_input.get("notify", [])))}
                return self.async_create_entry(title="", data=options)
        stored, known = options.get(LOCKS_OPTION, {}), {target["value"] for target in targets}
        suggested = user_input if user_input is not None else {
            "entities": [entity_id for entity_id in stored.get("entities", []) if self.hass.states.get(entity_id)],
            "notify": [target for target in stored.get("notify", []) if target in known]}
        return self.async_show_form(step_id="locks", errors=errors, data_schema=self.add_suggested_values_to_schema(vol.Schema({
            vol.Optional("entities"): selector.EntitySelector(selector.EntitySelectorConfig(multiple=True, filter=[
                {"domain": "lock"}, {"domain": "cover", "device_class": sorted(SECURED_COVERS)}])),
            vol.Optional("notify"): selector.SelectSelector(selector.SelectSelectorConfig(
                options=targets, multiple=True, mode=selector.SelectSelectorMode.LIST)),
        }), suggested))
