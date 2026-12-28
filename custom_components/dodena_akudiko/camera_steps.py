"""Options for the page "Kamera": which camera is shown at which device, its name and its section."""
import probatio as vol
from homeassistant.helpers import selector

from .cameras import DEFAULTS, NAME_LENGTH, cameras
from .const import CAMERAS_OPTION, DOORBELL_OPTION
from .doorbell_steps import number
from .location import clean


class CameraSteps:
    """Part of the options flow."""

    async def async_step_camera(self, user_input=None):
        if user_input is not None:
            self._camera = user_input["camera"]
            return await self.async_step_camera_details()
        return self.async_show_form(step_id="camera", data_schema=vol.Schema({
            vol.Required("camera"): selector.EntitySelector(selector.EntitySelectorConfig(domain="camera"))}))

    async def async_step_camera_details(self, user_input=None):
        from .config_flow import choices, pods
        options, errors = self.current, {}
        state = self.hass.states.get(self._camera)
        name = state.name if state else self._camera
        available = [(pod, label) for pod, label in pods(self.hass) if pod in options.get("pods", {})]
        existing = {"name": clean(name, NAME_LENGTH), **DEFAULTS, "pods": [pod for pod, _ in available],
                    **cameras(options).get(self._camera, {})}
        if user_input is not None:
            shown, devices = clean(user_input["name"], NAME_LENGTH), user_input.get("pods", [])
            if not shown:
                errors["name"] = "camera_name"
            else:
                stored = options.setdefault(CAMERAS_OPTION, {})
                stored[self._camera] = {"name": shown, "pods": devices, **{key: int(user_input[key]) for key in DEFAULTS}}
                # The camera of the doorbell would otherwise return by itself.
                if not devices and self._camera != options.get(DOORBELL_OPTION, {}).get("camera"):
                    del stored[self._camera]
                return self.async_create_entry(title="", data=options)
        known = {pod for pod, _ in available}
        return self.async_show_form(
            step_id="camera_details", errors=errors, description_placeholders={"camera": name},
            data_schema=self.add_suggested_values_to_schema(vol.Schema({
                vol.Required("name"): str,
                vol.Optional("pods", default=[]): choices(available, multiple=True),
                vol.Required("x", default=existing["x"]): number(0, 100, 5, "%"),
                vol.Required("y", default=existing["y"]): number(0, 100, 5, "%"),
                vol.Required("zoom", default=existing["zoom"]): number(100, 400, 10, "%"),
            }), user_input or {"name": existing["name"], "pods": [pod for pod in existing["pods"] if pod in known]}))
