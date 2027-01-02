"""Speech output "AKUDIKO": passes every text on to another engine and chooses the mood of the voice.

Home Assistant gives an assistant one fixed voice. The voice "thorsten_emotional" of Piper has a speaker for
each mood, and only this entity sees the text in time to choose one of them. Everything else, such as the
languages, the voices and the sound itself, comes from the engine in the options.
"""
from __future__ import annotations

from collections.abc import AsyncGenerator, Mapping
from dataclasses import replace
from typing import Any

from homeassistant.components.tts import (ATTR_VOICE, TextToSpeechEntity, TTSAudioRequest, TTSAudioResponse, TtsAudioType, Voice,
                                          get_engine_instance)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, SPEECH_OPTION
from .moods import UNIQUE_ID, speaker

SPEAKER = "speaker"                     # option of Piper and other Wyoming services
LANGUAGE = "de-DE"                      # as long as no engine is there
PIPER = "wyoming"


def chosen_engine(hass: HomeAssistant, options: Mapping) -> str | None:
    """The engine of the options, otherwise Piper if it is there."""
    return options.get(SPEECH_OPTION) or next(
        (entity.entity_id for entity in er.async_get(hass).entities.values()
         if entity.domain == "tts" and entity.platform == PIPER and not entity.disabled_by), None)


def voice_is_there(hass: HomeAssistant, options: Mapping, engine: str | None) -> bool:
    """Whether the speech output of an assistant has been loaded. An engine that is no entity counts as loaded."""
    entry = er.async_get(hass).async_get(engine) if engine else None
    if entry and entry.platform == DOMAIN:
        engine = chosen_engine(hass, options)
    if not engine or not engine.startswith("tts."):
        return True
    state = hass.states.get(engine)
    return state is not None and state.state != STATE_UNAVAILABLE


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([MoodyVoice(entry)])


class MoodyVoice(TextToSpeechEntity):
    _attr_name = "AKUDIKO"
    _attr_unique_id = UNIQUE_ID

    def __init__(self, entry: ConfigEntry) -> None:
        self.entry = entry

    def engine(self) -> TextToSpeechEntity | None:
        chosen = chosen_engine(self.hass, self.entry.options)
        found = get_engine_instance(self.hass, chosen) if chosen and chosen != self.entity_id else None
        return found if isinstance(found, TextToSpeechEntity) else None

    def working(self) -> TextToSpeechEntity:
        if (engine := self.engine()) is None:
            raise HomeAssistantError("AKUDIKO: no speech output is set up")
        return engine

    # What the engine offers. These values are not cached, because it can be started or exchanged later.

    @property
    def supported_languages(self) -> list[str]:
        return engine.supported_languages if (engine := self.engine()) else [LANGUAGE]

    @property
    def default_language(self) -> str:
        return engine.default_language if (engine := self.engine()) else LANGUAGE

    @property
    def supported_options(self) -> list[str]:
        return list((engine.supported_options if (engine := self.engine()) else None) or [ATTR_VOICE])

    @property
    def default_options(self) -> dict[str, Any] | None:
        return engine.default_options if (engine := self.engine()) else None

    @callback
    def async_get_supported_voices(self, language: str) -> list[Voice] | None:
        return engine.async_get_supported_voices(language) if (engine := self.engine()) else None

    def async_supports_streaming_input(self) -> bool:
        return bool((engine := self.engine()) and engine.async_supports_streaming_input())

    # Speaking

    def with_mood(self, options: dict[str, Any], text: str) -> dict[str, Any]:
        """The options of a text. A speaker that was asked for stays."""
        chosen = speaker(options.get(ATTR_VOICE), text)
        return {SPEAKER: chosen, **options} if chosen and SPEAKER in self.supported_options else options

    async def async_get_tts_audio(self, message: str, language: str, options: dict[str, Any]) -> TtsAudioType:
        return await self.working().async_get_tts_audio(message, language, self.with_mood(options, message))

    async def async_stream_tts_audio(self, request: TTSAudioRequest) -> TTSAudioResponse:
        """Answers of AKUDIKO arrive as a whole; of the language model only the first words are known by now."""
        engine = self.working()
        first = await anext(request.message_gen, "")

        async def message() -> AsyncGenerator[str]:
            yield first
            async for part in request.message_gen:
                yield part

        return await engine.async_stream_tts_audio(
            replace(request, options=self.with_mood(request.options, first), message_gen=message()))
