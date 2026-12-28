"""Entity IDs that the language model has spelled a little differently.

The model knows the name "Waschmaschine läuft" and likes to write binary_sensor.waschmaschine_läuft or
..._laeuft instead of binary_sensor.waschmaschine_lauft. Such an ID can only mean this one entity.
"""
import re

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import slugify

LONGEST = 255
VOWELS = (("ae", "a"), ("oe", "o"), ("ue", "u"))


def spelling(name: str) -> str:
    """The same for "läuft", "laeuft" and "lauft"."""
    result = slugify(name)
    for written, short in VOWELS:
        result = result.replace(written, short)
    return result


def corrected(hass: HomeAssistant, entity_id: object) -> object:
    """The entity that is clearly meant; everything else stays as it is and is judged as usual."""
    registry = er.async_get(hass)
    if not isinstance(entity_id, str) or len(entity_id) > LONGEST or registry.async_get(entity_id):
        return entity_id
    domain, _, name = entity_id.strip().casefold().partition(".")
    if not re.search(r"\w", name):
        return entity_id
    wanted = spelling(name)
    found = [entity.entity_id for entity in registry.entities.values()
             if entity.domain == domain and not entity.disabled_by and spelling(entity.entity_id.partition(".")[2]) == wanted]
    return found[0] if len(found) == 1 else entity_id
