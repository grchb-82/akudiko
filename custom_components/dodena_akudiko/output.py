"""Another loudspeaker for a device: a player of Home Assistant that takes over answers, the briefing and the radio.

It is chosen for every AKUDIKO in the options. Tones, the alarm clock, alarms, the doorbell, calls and messages
always stay on the device, and so do questions, because the microphone opens as soon as they are over. If the player
cannot be used at the moment, the device speaks itself.
"""
from __future__ import annotations

import asyncio
import logging

from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.core import State
from homeassistant.exceptions import HomeAssistantError

from .const import CONFIRMED, ELSEWHERE, OUTPUT_OPTION, RADIO_OUTPUT_NAME
from .spoken_times import spoken_times

_LOGGER = logging.getLogger(__name__)
PATIENCE = 15                   # seconds until a player has taken a text
PLAYING = frozenset({"playing", "buffering"})


class Output:
    def __init__(self, management):
        self.m = management
        self.c = management.c

    def chosen(self, pod: str | None) -> str | None:
        """Player that the options name for a device."""
        return self.c.options.get("pods", {}).get(pod, {}).get(OUTPUT_OPTION)

    def state(self, pod: str | None) -> State | None:
        """State of this player, or None if it cannot be used."""
        state = self.c.hass.states.get(self.chosen(pod) or "")
        return state if state and state.state not in ("unavailable", "unknown") else None

    def player(self, pod: str | None) -> str | None:
        return state.entity_id if (state := self.state(pod)) else None

    @staticmethod
    def announces(state: State) -> bool:
        """Whether a player goes on with its music after a text."""
        return bool(state.attributes.get("supported_features", 0) & MediaPlayerEntityFeature.MEDIA_ANNOUNCE)

    async def speak(self, pod: str | None, text: str | None) -> bool:
        """Read a text aloud on the player. False if the device has to do it."""
        state = self.state(pod)
        if state is None or not (text or "").strip():
            return False
        # A player without announcements would end its music. Some never tell that they play the radio.
        busy = state.state in PLAYING or state.entity_id in self.m.radio.elsewhere.values()
        if busy and not self.announces(state):
            return False
        from homeassistant.components import tts
        pipeline = self.m.filter_comparison.pipeline(pod)
        if not pipeline or not pipeline.tts_engine:
            return False
        options = {tts.ATTR_VOICE: pipeline.tts_voice} if pipeline.tts_voice else {}
        await self.m.radio.courtesy.end(pod)        # an answer is as loud as usual
        try:
            source = tts.generate_media_source_id(self.c.hass, spoken_times(text), pipeline.tts_engine, pipeline.tts_language, options)
            async with asyncio.timeout(PATIENCE):
                await self.c.hass.services.async_call("media_player", "play_media", {
                    "entity_id": state.entity_id, "media_content_id": source, "media_content_type": "music",
                    **({"announce": True} if self.announces(state) else {})}, blocking=True)
        except (HomeAssistantError, TimeoutError, NotImplementedError) as err:
            # The error may contain the text, which can be personal.
            _LOGGER.warning("The chosen player could not speak, AKUDIKO does it itself: %s", type(err).__name__)
            return False
        return True

    async def instead(self, pod: str | None, answer: str, expects_answer: bool) -> str:
        """What the device gets for an answer: the answer itself, or a marker if the player speaks."""
        if expects_answer or "AKUDIKO_" in (answer or "") or not await self.speak(pod, answer):
            return answer
        # Older firmware only knows the marker that it confirms with a tone.
        return ELSEWHERE if self.m.offers(pod, "text", RADIO_OUTPUT_NAME) else CONFIRMED
