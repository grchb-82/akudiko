"""Options for the doorbell: camera, section of its picture and duration."""
import probatio as vol
from homeassistant.helpers import selector

from .const import DOORBELL_OPTION
from .doorbell import settings


def number(lowest: int, highest: int, step: int, unit: str):
    return selector.NumberSelector(selector.NumberSelectorConfig(
        min=lowest, max=highest, step=step, unit_of_measurement=unit, mode=selector.NumberSelectorMode.SLIDER))


class DoorbellSteps:
    """Part of the options flow."""

    async def async_step_doorbell(self, user_input=None):
        options = self.current
        if user_input is not None:
            options[DOORBELL_OPTION] = {
                "camera": user_input.get("camera") or "", "keep_open": user_input["keep_open"],
                **{key: int(user_input[key]) for key in ("seconds", "x", "y", "zoom")}}
            return self.async_create_entry(title="", data=options)
        config = settings(options)
        return self.async_show_form(step_id="doorbell", data_schema=self.add_suggested_values_to_schema(vol.Schema({
            vol.Optional("camera"): selector.EntitySelector(selector.EntitySelectorConfig(domain="camera")),
            vol.Required("seconds", default=config["seconds"]): number(10, 120, 5, "s"),
            vol.Required("x", default=config["x"]): number(0, 100, 5, "%"),
            vol.Required("y", default=config["y"]): number(0, 100, 5, "%"),
            vol.Required("zoom", default=config["zoom"]): number(100, 400, 10, "%"),
            vol.Required("keep_open", default=config["keep_open"]): bool,
        }), {"camera": config["camera"]} if config["camera"] else {}))
