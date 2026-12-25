"""Optional log of what the pods understood and did; off unless switched on in the options."""
import logging

from homeassistant.helpers import area_registry as ar

from .const import VOICE_LOG_OPTION

_LOGGER = logging.getLogger(__name__)


def write(coordinator, pod: str | None, message: str) -> None:
    """One line for a pod. Requests that do not come from a pod are never written."""
    options = coordinator.options
    if not options.get(VOICE_LOG_OPTION) or pod not in options.get("pods", {}):
        return
    area = ar.async_get(coordinator.hass).async_get_area(options["pods"][pod].get("area", ""))
    # Warning level, so that the lines appear in the log without further settings.
    _LOGGER.warning("Sprachprotokoll [%s] %s", area.name if area else "ohne Raum", message)
