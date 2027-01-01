"""Mood of the voice. The answer itself decides it, so that the same text always sounds the same."""
import re

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN

UNIQUE_ID = f"{DOMAIN}_speech"                  # of the speech output, see tts.py
NEUTRAL, SLEEPY = "neutral", "sleepy"           # names of the speakers in the voice "thorsten_emotional" of Piper
EMOTIONAL = re.compile(r"thorsten[_-]emotional")
SLEPT = re.compile(r"\bDein Schlafwert ist (\d{1,3})(?:,\d+)? von 100\b")      # see dodena/soma.py
BAD_SLEEP = 50


def mood_of(text: str) -> str:
    """For example sleepy after a bad night, otherwise neutral."""
    slept = SLEPT.search(text)
    return SLEEPY if slept and int(slept[1]) < BAD_SLEEP else NEUTRAL


def speaker(voice: str | None, text: str) -> str | None:
    """Speaker for a text, or None if the voice has no moods."""
    return mood_of(text) if voice and EMOTIONAL.search(voice) else None


def own_voices(hass: HomeAssistant) -> list[str]:
    """The speech output of AKUDIKO, which must not pass its texts on to itself."""
    found = er.async_get(hass).async_get_entity_id("tts", DOMAIN, UNIQUE_ID)
    return [found] if found else []
