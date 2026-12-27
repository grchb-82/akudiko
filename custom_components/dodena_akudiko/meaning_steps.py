"""Options for the meaning of "on" and "off" of helpers."""
import probatio as vol
from homeassistant.helpers import selector

from .const import MEANINGS_OPTION
from .meanings import CHANGEABLE, DOMAINS

LONGEST = 60


class MeaningSteps:
    """Part of the options flow."""

    async def async_step_meaning(self, user_input=None):
        """Choose a helper; one that is described already keeps its texts."""
        if user_input is not None:
            self._helper = user_input["entity"]
            return await self.async_step_meaning_details()
        return self.async_show_form(step_id="meaning", data_schema=vol.Schema({
            vol.Required("entity"): selector.EntitySelector(selector.EntitySelectorConfig(domain=list(DOMAINS)))}))

    async def async_step_meaning_details(self, user_input=None):
        options, errors = self.current, {}
        meanings = options.setdefault(MEANINGS_OPTION, {})
        existing, domain = meanings.get(self._helper, {}), self._helper.partition(".")[0]
        if user_input is not None:
            texts = {key: " ".join((user_input.get(key) or "").split())[:LONGEST] for key in ("on", "off")}
            if user_input["remove"]:
                meanings.pop(self._helper, None)
                return self.async_create_entry(title="", data=options)
            if not all(texts.values()):
                errors["base"] = "meaning_missing"
            elif user_input["done"] != "none" and domain not in CHANGEABLE:
                errors["done"] = "meaning_read_only"
            else:
                meanings[self._helper] = {**texts, "done": user_input["done"]}
                if self._helper not in options.setdefault("allowed_entities", []):
                    # Whoever describes a helper wants it to be asked for.
                    options["allowed_entities"] = sorted([*options["allowed_entities"], self._helper])
                return self.async_create_entry(title="", data=options)
        state = self.hass.states.get(self._helper)
        return self.async_show_form(
            step_id="meaning_details", errors=errors,
            description_placeholders={"entity": state.name if state else self._helper},
            data_schema=self.add_suggested_values_to_schema(vol.Schema({
                vol.Required("on"): str, vol.Required("off"): str,
                vol.Required("done", default=existing.get("done", "none")): selector.SelectSelector(selector.SelectSelectorConfig(
                    options=["none", "on", "off"], translation_key="done", mode=selector.SelectSelectorMode.DROPDOWN)),
                vol.Required("remove", default=False): bool,
            }), user_input or {key: existing[key] for key in ("on", "off") if key in existing}))
