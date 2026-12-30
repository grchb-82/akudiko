"""Sound that the devices play when another one has heard the doorbell.

The ring tone of a call is part of the firmware. A recording comes from the device that has learnt the
doorbell, a file from the options. Both lie as WAV files in the folder of wake_word.py.
"""
from __future__ import annotations

from array import array
import io
from pathlib import Path
import subprocess
import sys
import wave

STANDARD, RECORDING, FILE = "standard", "recording", "file"
NAMES = {RECORDING: "klingel-aufnahme.wav", FILE: "klingel-eigener-ton.wav"}
RATE, HEADER = 16000, 44                # samples per second, 16 bit, one channel; bytes before them
SHORTEST, LONGEST, REST = 0.3, 5.0, 0.4         # seconds; silence at the end keeps two sounds apart
MOST_BYTES = HEADER + round((LONGEST + REST) * RATE) * 2
STANDARD_SECONDS = 1.0                  # the ring tone of a call
PEAK = 26214                            # 80 % of the loudest level, like in the firmware
PATIENCE = 20                           # seconds for ffmpeg


def seconds(sound: bytes | None) -> float:
    return (len(sound) - HEADER) / 2 / RATE if sound else STANDARD_SECONDS


def valid(sound: bytes) -> bool:
    """Whether this is a sound that the devices can play, in the only form they get."""
    if not HEADER + SHORTEST * RATE * 2 <= len(sound) <= MOST_BYTES:
        return False
    try:
        with wave.open(io.BytesIO(sound)) as file:
            return (file.getnchannels(), file.getsampwidth(), file.getframerate()) == (1, 2, RATE) and (
                file.getnframes() * 2 + HEADER == len(sound))
    except (EOFError, wave.Error):
        return False


def finish(samples: bytes) -> bytes | None:
    """WAV file of raw samples: as loud as possible, with a soft end and silence after it."""
    sound = array("h", samples[:min(len(samples) // 2, round(LONGEST * RATE)) * 2])
    if sys.byteorder == "big":
        sound.byteswap()
    peak = max(map(abs, sound), default=0)
    if len(sound) < SHORTEST * RATE or peak < 100:
        return None
    gain, fade = PEAK / peak, RATE // 10
    sound = array("h", (round(value * gain * min(1.0, (len(sound) - place) / fade)) for place, value in enumerate(sound)))
    if sys.byteorder == "big":
        sound.byteswap()
    target = io.BytesIO()
    with wave.open(target, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(sound.tobytes() + bytes(round(REST * RATE) * 2))
    return target.getvalue()


def load(folder: Path, kind: str) -> bytes | None:
    """The chosen sound; without one the devices use the ring tone of a call."""
    try:
        sound = (folder / NAMES[kind]).read_bytes()
    except (KeyError, OSError):
        return None
    return sound if valid(sound) else None


def store(folder: Path, kind: str, sound: bytes) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / NAMES[kind]).write_bytes(sound)


def convert(binary: str, source: Path) -> bytes | None:
    """The beginning of any audio file as a sound for the devices."""
    try:
        result = subprocess.run(
            [binary, "-nostdin", "-loglevel", "quiet", "-protocol_whitelist", "file", "-i", f"file:{source}", "-vn", "-t", str(LONGEST),
             "-ac", "1", "-ar", str(RATE), "-f", "s16le", "pipe:1"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=PATIENCE, check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return finish(result.stdout)
