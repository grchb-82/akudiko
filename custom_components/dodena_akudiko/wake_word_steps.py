"""Options for the second wake word: state of the model and of the recordings."""
import probatio as vol
from homeassistant.helpers import selector

from .wake_word import FOLDER, count_recordings, delete_recordings, read_model


class WakeWordSteps:
    """Part of the options flow."""

    async def async_step_wake_word(self, user_input=None):
        wake_word = self.config_entry.runtime_data.management.wake_word
        counts = await wake_word.run(count_recordings)
        if user_input is not None:
            await wake_word.run(delete_recordings, [name for name in user_input.get("delete", []) if name in counts])
            return self.async_create_entry(title="", data=self.current)
        model, problem = await wake_word.run(read_model)
        return self.async_show_form(
            step_id="wake_word", description_placeholders={
                "folder": f"/config/{FOLDER}", "model": "✓" if model else "✗" if problem else "–",
                "recordings": ", ".join(f"{name}: {count}" for name, count in counts.items()) or "–"},
            data_schema=vol.Schema({vol.Optional("delete"): selector.SelectSelector(selector.SelectSelectorConfig(
                options=[{"value": name, "label": f"{name} ({count})"} for name, count in counts.items()],
                multiple=True, mode=selector.SelectSelectorMode.LIST))}))
