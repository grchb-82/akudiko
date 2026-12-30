"""Options for buses and trains."""
import probatio as vol

from .const import TRANSIT_OPTION
from .transit import settings

LINKS = {"rules": "https://transitous.org/api/", "sources": "https://transitous.org/sources/"}


class TransitSteps:
    """Part of the options flow."""

    async def async_step_transit(self, user_input=None):
        options = self.current
        if user_input is not None:
            options[TRANSIT_OPTION] = {"saved": user_input["saved"], "search": user_input["search"]}
            return self.async_create_entry(title="", data=options)
        config = settings(options)
        return self.async_show_form(step_id="transit", description_placeholders=LINKS, data_schema=vol.Schema({
            vol.Required("saved", default=config["saved"]): bool,
            vol.Required("search", default=config["search"]): bool,
        }))
