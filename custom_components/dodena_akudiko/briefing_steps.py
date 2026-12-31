"""Options for the briefing of the day, person by person."""
import probatio as vol
from homeassistant.helpers import selector

from .briefing import PARTS
from .const import BRIEFING_OPTION


def many(options: list, translation_key: str | None = None):
    texts = {"translation_key": translation_key} if translation_key else {}
    return selector.SelectSelector(selector.SelectSelectorConfig(
        options=options, multiple=True, mode=selector.SelectSelectorMode.LIST, **texts))


class BriefingSteps:
    """Part of the options flow."""

    async def async_step_briefing(self, user_input=None):
        """Choose a person who has a beacon."""
        persons = self.config_entry.runtime_data.management.briefing.persons()
        if not persons:
            return self.async_abort(reason="no_persons")
        if user_input is not None:
            self._briefed = user_input["person"]
            return await self.async_step_briefing_details()
        return self.async_show_form(step_id="briefing", data_schema=vol.Schema({
            vol.Required("person"): selector.SelectSelector(selector.SelectSelectorConfig(
                options=[{"value": person, "label": name} for person, name in sorted(persons.items(), key=lambda pair: pair[1].casefold())],
                mode=selector.SelectSelectorMode.DROPDOWN))}))

    async def async_step_briefing_details(self, user_input=None):
        options, errors = self.current, {}
        briefing, person = self.config_entry.runtime_data.management.briefing, self._briefed
        others = {key: name for key, name in briefing.about().items() if key != person}
        if user_input is not None:
            if user_input["from"] >= user_input["to"]:
                errors["to"] = "briefing_time"
            else:
                options.setdefault(BRIEFING_OPTION, {})[person] = {
                    **{key: user_input[key] for key in ("automatic", "from", "to")},
                    "parts": [part for part in PARTS if part in user_input.get("parts", [])],
                    "calendars": sorted(user_input.get("calendars", [])),
                    "informed": [key for key in others if key in user_input.get("informed", [])]}
                return self.async_create_entry(title="", data=options)
        config = briefing.settings(person)
        choices = [{"value": key, "label": name} for key, name in sorted(others.items(), key=lambda pair: pair[1].casefold())]
        suggested = user_input or {**config, "informed": [key for key in config["informed"] if key in others]}
        return self.async_show_form(
            step_id="briefing_details", errors=errors, description_placeholders={"person": briefing.persons().get(person, "–")},
            data_schema=self.add_suggested_values_to_schema(vol.Schema({
                vol.Required("automatic", default=False): bool,
                vol.Required("from"): selector.TimeSelector(),
                vol.Required("to"): selector.TimeSelector(),
                vol.Optional("parts"): many(list(PARTS), "briefing_parts"),
                vol.Optional("calendars"): selector.EntitySelector(selector.EntitySelectorConfig(domain="calendar", multiple=True)),
                vol.Optional("informed"): many(choices),
            }), suggested))
