"""Options for the radio: search terms for the stations, with a look at what they find."""
import probatio as vol
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import selector

from .const import RADIO_OPTION
from .radio import COUNTRY, DEFAULTS, LOCAL, MOST, matching, search, split

LONGEST = 200                    # characters of all terms


class RadioSteps:
    """Part of the options flow."""

    async def async_step_radio(self, user_input=None):
        errors, entered = {}, getattr(self, "_radio", None) or DEFAULTS | self.current.get(RADIO_OPTION, {})
        if user_input is not None:
            entered = {"terms": ", ".join(split(user_input["terms"])), "exclude": ", ".join(split(user_input.get("exclude", ""))),
                       "source": user_input["source"]}
            if not entered["terms"] or len(entered["terms"]) > LONGEST:
                errors["terms"] = "radio_terms"
            else:
                try:
                    found = await search(self.hass, entered["source"])
                except (HomeAssistantError, TimeoutError):
                    errors["base"] = "radio_search"
                else:
                    self._radio = entered
                    self._radio_found = matching(found, split(entered["terms"]), split(entered["exclude"]))[:MOST]
                    return await self.async_step_radio_found()
        return self.async_show_form(step_id="radio", errors=errors, data_schema=self.add_suggested_values_to_schema(vol.Schema({
            vol.Required("terms"): str,
            vol.Optional("exclude"): str,
            vol.Required("source"): selector.SelectSelector(selector.SelectSelectorConfig(
                options=[LOCAL, COUNTRY], translation_key="radio_source", mode=selector.SelectSelectorMode.DROPDOWN)),
        }), entered))

    async def async_step_radio_found(self, user_input=None):
        """Nothing is stored before the stations have been seen."""
        return self.async_show_menu(step_id="radio_found", menu_options=["radio_save", "radio"], description_placeholders={
            "count": str(len(self._radio_found)), "stations": ", ".join(station.name for station in self._radio_found) or "–"})

    async def async_step_radio_save(self, user_input=None):
        return self.async_create_entry(title="", data=self.current | {RADIO_OPTION: self._radio})
