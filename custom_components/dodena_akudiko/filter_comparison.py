"""Comparison of the noise filters: which level does the speech recognition understand best?

The page "Filtertest" of a device records five known sentences. Each recording goes to
the speech recognition of the device's own assistant once per level, with the same filter
that Home Assistant applies to real commands. The sentences are only compared and never
carried out. Until the page is left, the device can play each recording as it sounds with
one level. The recordings are only in memory and never stored.
"""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from functools import partial
import logging

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from . import voice_log
from .const import TRANSFER_ACTION
from .policy import Denied
from .sentences import words
from .wake_word import COMPARISON, LONGEST, RATE, SHORTEST

_LOGGER = logging.getLogger(__name__)
# Short, and wrongly understood in everyday use. The display has room for 20 characters.
SENTENCES = ("Roter Alarm", "Schilde hoch", "Licht an", "Heizung aus", "Wie wird das Wetter")
# Options of the setting "Rauschfilter" and their levels in Home Assistant, as in voice_filter.yaml.
LEVELS = {"Aus": 0, "Leicht": 1, "Mittel": 2}
DURATION = 900.0            # seconds a device may send the sentences and listen to them
PATIENCE = 20               # seconds for one answer of the speech recognition
RESULT = "R"
FAILED = "error"


@dataclass
class Run:
    """One pass of a device through all sentences."""
    until: float
    sounds: dict[int, bytes] = field(default_factory=dict)        # number of a sentence -> recording
    done: int = 0
    answered: bool = False
    hits: dict[str, int] = field(default_factory=lambda: dict.fromkeys(LEVELS, 0))
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)      # one sentence after the other

    @property
    def info(self) -> str:
        return f"{self.done};{','.join(str(hits) for hits in self.hits.values())}"


class FilterComparison:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.runs: dict[str, Run] = {}

    def clear(self) -> None:
        self.runs.clear()

    async def begin(self, pod: str) -> None:
        """A device wants to record the sentences."""
        self.m.wake_word.revoke(pod)
        self.runs.pop(pod, None)
        try:
            self.c.verify_origin(pod)
        except Denied:
            return
        wake_word = self.m.wake_word
        run = self.runs[pod] = Run(wake_word.clock() + DURATION)
        await wake_word.invite(pod, COMPARISON, DURATION, ";".join(SENTENCES), partial(self.receive, pod, run),
                               partial(self.play, pod, run))

    def end(self, pod: str) -> None:
        """The page was left; all recordings are dropped."""
        self.runs.pop(pod, None)

    def update(self) -> None:
        """Drop recordings of devices that did not report the end, for example after a restart."""
        now = self.m.wake_word.clock()
        self.runs = {pod: run for pod, run in self.runs.items() if run.until > now}

    async def receive(self, pod: str, run: Run, number: int, sound: bytes) -> bool:
        """Accept one recording. The device goes on while the sentence is being recognised."""
        if (self.runs.get(pod) is not run or number >= len(SENTENCES) or number in run.sounds or len(sound) % 2
                or not SHORTEST * RATE * 2 <= len(sound) <= LONGEST * RATE * 2):
            return False
        run.sounds[number] = sound
        self.c.hass.async_create_task(self.compare(pod, run, SENTENCES[number], sound))
        return True

    async def play(self, pod: str, run: Run, number: int, content: bytes) -> bytes:
        """Recording with the level that the device names, as the speech recognition has got it."""
        level, sound = content[0] if content else None, run.sounds.get(number)
        if self.runs.get(pod) is not run or sound is None or level not in LEVELS.values():
            raise ValueError("unknown recording")
        return await self.c.hass.async_add_executor_job(reduce_noise, sound, level)

    async def compare(self, pod: str, run: Run, sentence: str, sound: bytes) -> None:
        """Recognise one recording with every level and tell the device the hits so far."""
        async with run.lock:
            if self.runs.get(pod) is not run:
                return
            understood = {}
            try:
                for name, level in LEVELS.items():
                    filtered = await self.c.hass.async_add_executor_job(reduce_noise, sound, level)
                    understood[name] = await self.recognise(pod, filtered)
            except Exception as err:  # speech recognition is an integration of its own and may fail in any way
                _LOGGER.warning("Filter test: speech recognition failed: %s", type(err).__name__)
                return await self.report(pod, run, FAILED)
            for name, text in understood.items():
                run.answered |= bool(text)
                run.hits[name] += words(text) == words(sentence)
            run.done += 1
            voice_log.write(self.c, pod, f"Filtertest „{sentence}“: "
                            + ", ".join(f"{name} „{text}“" for name, text in understood.items()))
            # Some services report a failure and silence in the same way.
            failed = run.done == len(SENTENCES) and not run.answered
            await self.report(pod, run, FAILED if failed else run.info)

    async def report(self, pod: str, run: Run, info: str) -> None:
        if self.runs.get(pod) is not run:
            return
        if info == FAILED:
            self.runs.pop(pod)
        try:
            await self.m.run_pod_action(pod, TRANSFER_ACTION, kind=RESULT, host="", port=0, key="", info=info)
        except (Denied, HomeAssistantError, TimeoutError) as err:
            _LOGGER.debug("Filter test: a device could not be reached: %s", type(err).__name__)

    async def recognise(self, pod: str, sound: bytes) -> str:
        """Text that the speech recognition of the device's assistant understands; empty if none."""
        from homeassistant.components import stt

        pipeline = self.pipeline(pod)
        engine = stt.async_get_speech_to_text_engine(self.c.hass, pipeline.stt_engine) if pipeline.stt_engine else None
        if engine is None:
            raise HomeAssistantError("no speech recognition")
        metadata = stt.SpeechMetadata(
            language=pipeline.stt_language or self.c.hass.config.language, format=stt.AudioFormats.WAV,
            codec=stt.AudioCodecs.PCM, bit_rate=stt.AudioBitRates.BITRATE_16,
            sample_rate=stt.AudioSampleRates.SAMPLERATE_16000, channel=stt.AudioChannels.CHANNEL_MONO)
        process = (engine.async_process_audio_stream if isinstance(engine, stt.Provider)
                   else engine.internal_async_process_audio_stream)
        async with asyncio.timeout(PATIENCE):
            result = await process(metadata, chunks(sound))
        return (result.text or "").strip() if result.result == stt.SpeechResultState.SUCCESS else ""

    def pipeline(self, pod: str):
        """Assistant that is chosen for a device, otherwise the preferred one."""
        from homeassistant.components import assist_pipeline

        registry = er.async_get(self.c.hass)
        selected = next((entry.entity_id for entry in er.async_entries_for_device(registry, pod)
                         if entry.domain == "select" and entry.platform == "esphome"
                         and entry.unique_id.endswith("-pipeline")), None)
        state = self.c.hass.states.get(selected) if selected else None
        found = next((pipeline for pipeline in assist_pipeline.async_get_pipelines(self.c.hass)
                      if state and pipeline.name == state.state), None)
        return found or assist_pipeline.async_get_pipeline(self.c.hass)


def reduce_noise(sound: bytes, level: int) -> bytes:
    """The filter that Home Assistant applies to spoken commands."""
    from homeassistant.components.assist_pipeline.audio_enhancer import MicroVadSpeexEnhancer

    enhancer = MicroVadSpeexEnhancer(auto_gain=0, noise_suppression=level, is_vad_enabled=False)
    return b"".join(enhancer.enhance_chunk(piece, 10 * number).audio for number, piece in enumerate(pieces(sound)))


def pieces(sound: bytes) -> list[bytes]:
    """Parts of 10 ms, as the filter needs them; a shorter rest is left out."""
    size = RATE // 100 * 2
    return [sound[start:start + size] for start in range(0, len(sound) - size + 1, size)]


async def chunks(sound: bytes) -> AsyncIterator[bytes]:
    for piece in pieces(sound):
        yield piece
