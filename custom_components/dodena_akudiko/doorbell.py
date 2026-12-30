"""Doorbell: when a device has recognised its sound, all devices show the camera at the door.

The devices learn and recognise the sound themselves, see doorbell_sound.h of the firmware.
camera_reader.py reads the camera; every device fetches the latest picture over the encrypted
connection of wake_word.py as soon as it has shown the one before. It gets the whole picture, or
after a tap a section that fills the round display. Older devices only know the section.
Devices that have not heard the doorbell themselves play a sound twice, see doorbell_sound.py.
"""
from __future__ import annotations

import asyncio
from functools import partial
import io
import logging

from . import doorbell_sound
from .camera_reader import START, CameraReader, ffmpeg_arguments, rgb565
from .const import DOORBELL_NAME, DOORBELL_OPTION
from .policy import Denied
from .wake_word import COMPARISON, PHONE, PICTURE, SAMPLE, SOUND, TICKET

_LOGGER = logging.getLogger(__name__)
SIZE = 240                              # width and height of the display
WHOLE = 144                             # height at most of the whole picture; the frame needs the rest
SECTION_BYTES, WHOLE_BYTES = SIZE * SIZE * 2, SIZE * WHOLE * 2      # RGB565, high byte first
ASK_WHOLE, ASK_SOUND = b"\x01", b"\x02"         # contents of a request for the whole picture or the sound
DEFAULTS = {"camera": "", "seconds": 30, "x": 50, "y": 50, "zoom": 100, "keep_open": False, "tone": doorbell_sound.STANDARD}
# Until then a device may begin to play the sound, and the others may still take its end for the doorbell.
LATEST, ECHO = 4.0, 1.5
LEARNING = 300.0                        # seconds in which nobody reacts, if a device does not tell the end
RETRY = 30.0                            # seconds until a stream that shall stay open is opened again


def settings(options: dict) -> dict:
    return {**DEFAULTS, **options.get(DOORBELL_OPTION, {})}


def arguments(source: str, config: dict) -> list[str]:
    """Arguments for ffmpeg: a square of the picture in the size of the display, and below it the whole picture."""
    side = f"min(iw,ih)*100/{int(config['zoom'])}"
    square = f"crop=w='{side}':h='{side}':x='(iw-ow)*{int(config['x'])}/100':y='(ih-oh)*{int(config['y'])}/100'"
    # A colour that no camera shows fills the rest, so that the size of the picture can be found again.
    whole = f"scale={SIZE}:{WHOLE}:force_original_aspect_ratio=decrease,format=rgb24,pad={SIZE}:{WHOLE}:(ow-iw)/2:(oh-ih)/2:magenta"
    return ffmpeg_arguments(source, f"split[a][b];[a]{square},scale={SIZE}:{SIZE},format=rgb24[c];[b]{whole}[d];[c][d]vstack", "rgb565be")


def convert(image: bytes, config: dict) -> bytes:
    """The same for a single picture, if a camera has no stream."""
    from PIL import Image
    with Image.open(io.BytesIO(image)) as opened:
        side = max(1, int(min(opened.size) * 100 / config["zoom"]))
        left = (opened.width - side) * config["x"] // 100
        top = (opened.height - side) * config["y"] // 100
        colours = opened.convert("RGB")
        scale = min(SIZE / opened.width, WHOLE / opened.height)
        size = max(1, round(opened.width * scale)), max(1, round(opened.height * scale))
        both = Image.new("RGB", (SIZE, SIZE + WHOLE), "magenta")
        both.paste(colours.resize((SIZE, SIZE), box=(left, top, left + side, top + side)), (0, 0))
        both.paste(colours.resize(size), ((SIZE - size[0]) // 2, SIZE + (WHOLE - size[1]) // 2))
    return rgb565(both.tobytes())


def whole(picture: bytes) -> bytes:
    """Width, height and pixels of the whole picture without the colour around it, always equally long."""
    content, line = picture[SECTION_BYTES:], SIZE * 2

    def filled(row: int, column: int) -> bool:
        place = row * line + column * 2
        colour = content[place] << 8 | content[place + 1]
        return not (colour >> 11 >= 30 and colour >> 5 & 63 <= 3 and colour & 31 >= 30)
    # The colour is either above and below or on both sides; a few lines through the middle find it.
    middle = (-6, 0, 6)
    rows = [row for row in range(WHOLE) if any(filled(row, SIZE // 2 + shift) for shift in middle)] or [0]
    columns = [column for column in range(SIZE) if any(filled(WHOLE // 2 + shift, column) for shift in middle)] or [0]
    left, right = columns[0] * 2, columns[-1] * 2 + 2
    lines = [content[row * line + left:row * line + right] for row in range(rows[0], rows[-1] + 1)]
    return bytes(((right - left) // 2, len(lines))) + b"".join(lines).ljust(WHOLE_BYTES, b"\0")


class Doorbell(CameraReader):
    title = "Doorbell"
    picture_bytes = SECTION_BYTES + WHOLE_BYTES

    def __init__(self, management):
        super().__init__(management.c)
        self.m = management
        self.config = DEFAULTS
        self.rest = float("-inf")            # until then every ringing is the last one
        self.until = float("-inf")           # until then pictures are needed
        self.sound: bytes | None = None      # None is the ring tone of a call
        self.learning: dict[str, float] = {}         # device that learns the doorbell -> until when at most

    def clear(self) -> None:
        self.stop()
        self.until = float("-inf")

    async def update(self) -> None:
        """Keep the stream open if the administrator wants that."""
        config = settings(self.c.options)
        if config["camera"] and config["keep_open"] and self.clock() - self.opened >= RETRY:
            self.open(config)

    async def ring(self, pod: str, test: bool = False) -> None:
        """A device has recognised the doorbell, or somebody wants to see the picture of the camera."""
        try:
            self.c.verify_origin(pod)
        except Denied:
            return
        now = self.clock()
        config = settings(self.c.options)
        size, pause = -1, 0.0
        if not test:
            self.learning.pop(pod, None)     # a device that learns does not report a ringing
            if now < self.rest or any(now < until for until in self.learning.values()):
                return
            self.rest = now + LATEST         # another device hears the same ringing
            self.sound = await self.m.wake_word.run(doorbell_sound.load, config["tone"])
            size, pause = len(self.sound or b""), LATEST + 2 * doorbell_sound.seconds(self.sound) + ECHO
            self.rest = now + pause
        self.until = max(self.until, now + config["seconds"] + START)
        if config["camera"]:
            self.open(config)
        else:
            _LOGGER.warning("Doorbell: no camera is chosen in the options of AKUDIKO")
        pods = [pod] if test else list(self.c.options.get("pods", {}))
        await asyncio.gather(*(self.show(target, config, size, pause) for target in pods))

    def open(self, config: dict) -> None:
        """An open stream goes on; changed options end it, see "clear"."""
        self.config = config
        self.watch(config["camera"])

    async def show(self, pod: str, config: dict, size: int, pause: float) -> None:
        """Size of the sound: 0 is the ring tone of a call, -1 none. During the pause nobody listens for the doorbell."""
        wake_word = self.m.wake_word
        # Somebody is recording there, or registers an iPhone.
        busy = any(ticket.pod == pod and ticket.kind in (SAMPLE, COMPARISON, PHONE) for ticket in wake_word.tickets.values())
        if busy or not self.m.offers(pod, "event", DOORBELL_NAME):
            return
        info = f"{config['seconds']},{int(bool(config['camera']))},1,{size},{round(pause * 1000)}"
        await wake_word.invite(pod, PICTURE, config["seconds"] + START, info, play=partial(self.fetch, pod))

    async def fetch(self, pod: str, number: int, content: bytes) -> bytes:
        """The sound, or the latest picture for a device that has shown the one with this number."""
        if content == ASK_SOUND:
            return self.sound or b""
        latest, picture = await self.latest(number)
        return bytes((latest,)) + (whole(picture) if content == ASK_WHOLE else picture[:SECTION_BYTES])

    # Learning

    def learn(self, pod: str, begin: bool) -> None:
        """While a device learns the doorbell, the others shall not react to it."""
        self.learning.pop(pod, None)
        if begin:
            self.learning[pod] = self.clock() + LEARNING

    async def record(self, pod: str) -> None:
        """Somebody wants the recording of a device to be the sound."""
        try:
            self.c.verify_origin(pod)
        except Denied:
            return
        await self.m.wake_word.invite(pod, SOUND, TICKET, "", self.save)

    async def save(self, _number: int, sound: bytes) -> bool:
        if not doorbell_sound.valid(sound):
            return False
        try:
            await self.m.wake_word.run(doorbell_sound.store, doorbell_sound.RECORDING, sound)
        except OSError as err:
            _LOGGER.warning("Doorbell: the recording could not be saved: %s", type(err).__name__)
            return False
        options = self.c.options
        config = {**options.get(DOORBELL_OPTION, {}), "tone": doorbell_sound.RECORDING}
        self.c.hass.config_entries.async_update_entry(self.c.entry, options={**options, DOORBELL_OPTION: config})
        return True

    # Camera, see camera_reader.py

    def wanted(self) -> bool:
        return self.clock() < self.until

    def needed(self) -> bool:
        return self.config["keep_open"] or self.wanted()

    def arguments(self, source: str) -> list[str]:
        return arguments(source, self.config)

    def convert(self, image: bytes) -> bytes:
        return convert(image, self.config)
