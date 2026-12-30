"""Options for the doorbell: camera, section of its picture, duration and sound."""
import probatio as vol
from homeassistant.helpers import selector

from . import doorbell_sound
from .const import DOORBELL_OPTION
from .doorbell import settings


def number(lowest: int, highest: int, step: int, unit: str):
    return selector.NumberSelector(selector.NumberSelectorConfig(
        min=lowest, max=highest, step=step, unit_of_measurement=unit, mode=selector.NumberSelectorMode.SLIDER))


class DoorbellSteps:
    """Part of the options flow."""

    async def async_step_doorbell(self, user_input=None):
        options, errors = self.current, {}
        if user_input is not None:
            tone = user_input["tone"]
            if upload := user_input.get("tone_file"):
                tone = doorbell_sound.FILE
                if not await self._doorbell_file(upload):
                    errors["tone_file"] = "tone_file"
            elif tone != doorbell_sound.STANDARD and not await self._doorbell_run(doorbell_sound.load, tone):
                errors["tone"] = "tone_missing"
            if not errors:
                options[DOORBELL_OPTION] = {
                    "camera": user_input.get("camera") or "", "keep_open": user_input["keep_open"], "tone": tone,
                    **{key: int(user_input[key]) for key in ("seconds", "x", "y", "zoom")}}
                return self.async_create_entry(title="", data=options)
            user_input.pop("tone_file", None)        # an uploaded file can be read only once
        config = settings(options)
        return self.async_show_form(step_id="doorbell", errors=errors, data_schema=self.add_suggested_values_to_schema(vol.Schema({
            vol.Optional("camera"): selector.EntitySelector(selector.EntitySelectorConfig(domain="camera")),
            vol.Required("seconds", default=config["seconds"]): number(10, 120, 5, "s"),
            vol.Required("x", default=config["x"]): number(0, 100, 5, "%"),
            vol.Required("y", default=config["y"]): number(0, 100, 5, "%"),
            vol.Required("zoom", default=config["zoom"]): number(100, 400, 10, "%"),
            vol.Required("keep_open", default=config["keep_open"]): bool,
            vol.Required("tone", default=config["tone"]): selector.SelectSelector(selector.SelectSelectorConfig(
                options=[doorbell_sound.STANDARD, doorbell_sound.RECORDING, doorbell_sound.FILE], translation_key="doorbell_tone")),
            vol.Optional("tone_file"): selector.FileSelector(selector.FileSelectorConfig(accept="audio/*")),
        }), user_input or ({"camera": config["camera"]} if config["camera"] else {})))

    async def _doorbell_run(self, function, *arguments):
        return await self.config_entry.runtime_data.management.wake_word.run(function, *arguments)

    async def _doorbell_file(self, upload: str) -> bool:
        """Convert an uploaded file and keep only the result."""
        from homeassistant.components.ffmpeg import get_ffmpeg_manager
        from homeassistant.components.file_upload import process_uploaded_file

        def read(folder, binary: str) -> bool:
            with process_uploaded_file(self.hass, upload) as path:
                sound = doorbell_sound.convert(binary, path)
            if sound:
                doorbell_sound.store(folder, doorbell_sound.FILE, sound)
            return sound is not None
        try:
            return await self._doorbell_run(read, get_ffmpeg_manager(self.hass).binary)
        except (OSError, ValueError):
            return False
