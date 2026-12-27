"""Doorbell: when a device has recognised its sound, all devices show the camera at the door.

The devices learn and recognise the sound themselves, see doorbell_sound.h of the firmware. One
ffmpeg process reads the stream of the camera, cuts out a square and hands over finished pictures.
Every device fetches the latest one over the encrypted connection of wake_word.py as soon as it
has shown the one before. Pictures are kept in memory only, and only the last one.
"""
from __future__ import annotations

import asyncio
from functools import partial
import io
import logging
import time

from homeassistant.exceptions import HomeAssistantError

from .const import DOORBELL_NAME, DOORBELL_OPTION
from .policy import Denied
from .wake_word import COMPARISON, PHONE, PICTURE, SAMPLE, NotReady

_LOGGER = logging.getLogger(__name__)
SIZE = 240                              # width and height of the display
PICTURE_BYTES = SIZE * SIZE * 2         # RGB565, high byte first
PICTURES_PER_SECOND = 4
DEFAULTS = {"camera": "", "seconds": 30, "x": 50, "y": 50, "zoom": 100, "keep_open": False}
START = 15.0                            # seconds a camera may need until its first picture
AGAIN = 15.0                            # seconds in which further devices hear the same ringing
WAIT = 7.0                              # seconds a device waits for a new picture
RETRY = 30.0                            # seconds until a stream that shall stay open is opened again


def settings(options: dict) -> dict:
    return {**DEFAULTS, **options.get(DOORBELL_OPTION, {})}


def arguments(source: str, config: dict) -> list[str]:
    """Arguments for ffmpeg: a square of the picture in the size of the display."""
    side = f"min(iw,ih)*100/{int(config['zoom'])}"
    square = f"crop=w='{side}':h='{side}':x='(iw-ow)*{int(config['x'])}/100':y='(ih-oh)*{int(config['y'])}/100'"
    transport = ["-rtsp_transport", "tcp"] if source.startswith(("rtsp://", "rtsps://")) else []
    return ["-nostdin", "-loglevel", "quiet", *transport, "-i", source, "-an", "-vf",
            f"{square},scale={SIZE}:{SIZE},fps={PICTURES_PER_SECOND}", "-pix_fmt", "rgb565be", "-f", "rawvideo", "pipe:1"]


def convert(image: bytes, config: dict) -> bytes:
    """The same for a single picture, if a camera has no stream."""
    from PIL import Image
    with Image.open(io.BytesIO(image)) as opened:
        side = max(1, int(min(opened.size) * 100 / config["zoom"]))
        left = (opened.width - side) * config["x"] // 100
        top = (opened.height - side) * config["y"] // 100
        pixels = opened.convert("RGB").resize((SIZE, SIZE), box=(left, top, left + side, top + side)).tobytes()
    result = bytearray(PICTURE_BYTES)
    red, green, blue = pixels[0::3], pixels[1::3], pixels[2::3]
    result[0::2] = bytes((r & 0xF8) | (g >> 5) for r, g in zip(red, green))
    result[1::2] = bytes(((g & 0x1C) << 3) | (b >> 3) for g, b in zip(green, blue))
    return bytes(result)


class Doorbell:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.clock = time.monotonic
        self.heard = float("-inf")           # time of the last ringing
        self.until = float("-inf")           # until then pictures are needed
        self.opened = float("-inf")          # time of the last attempt to open the camera
        self.task: asyncio.Task | None = None
        self.picture = b""
        self.number = 0                      # 1 to 255, changes with every picture
        self.arrived = asyncio.Condition()

    def clear(self) -> None:
        if self.task:
            self.task.cancel()
            self.task = None
        self.picture, self.until = b"", float("-inf")

    async def update(self) -> None:
        """Keep the stream open if the administrator wants that."""
        config = settings(self.c.options)
        if config["camera"] and config["keep_open"] and self.clock() - self.opened >= RETRY:
            self.watch(config)

    async def ring(self, pod: str, test: bool = False) -> None:
        """A device has recognised the doorbell, or somebody wants to see the picture of the camera."""
        try:
            self.c.verify_origin(pod)
        except Denied:
            return
        now = self.clock()
        if not test:
            if now - self.heard < AGAIN:
                return
            self.heard = now
        config = settings(self.c.options)
        self.until = max(self.until, now + config["seconds"] + START)
        if config["camera"]:
            self.watch(config)
        pods = [pod] if test else list(self.c.options.get("pods", {}))
        await asyncio.gather(*(self.show(target, config) for target in pods))

    async def show(self, pod: str, config: dict) -> None:
        wake_word = self.m.wake_word
        # Somebody is recording there, or registers an iPhone.
        busy = any(ticket.pod == pod and ticket.kind in (SAMPLE, COMPARISON, PHONE) for ticket in wake_word.tickets.values())
        if busy or not self.m.offers(pod, "event", DOORBELL_NAME):
            return
        await wake_word.invite(pod, PICTURE, config["seconds"] + START, f"{config['seconds']},{int(bool(config['camera']))}",
                               play=partial(self.fetch, pod))

    async def fetch(self, pod: str, number: int, _content: bytes) -> bytes:
        """The latest picture for a device that has shown the one with this number."""
        try:
            async with asyncio.timeout(WAIT), self.arrived:
                await self.arrived.wait_for(lambda: self.picture and self.number != number)
                return bytes((self.number,)) + self.picture
        except TimeoutError as err:
            raise NotReady from err

    # Camera

    def watch(self, config: dict) -> None:
        if self.task and not self.task.done():
            return
        self.opened = self.clock()
        self.picture = b""
        self.task = self.c.hass.async_create_background_task(self.run(config), "akudiko_doorbell")

    def needed(self, config: dict) -> bool:
        return self.c.active and (config["keep_open"] or self.clock() < self.until)

    async def run(self, config: dict) -> None:
        from homeassistant.components import camera
        try:
            # Some addresses are valid only once, so an interrupted stream needs a new one.
            while self.needed(config) and (source := await camera.async_get_stream_source(self.c.hass, config["camera"])):
                if not await self.stream(source, config):
                    # The address may contain a password, so it is not mentioned.
                    _LOGGER.warning("Doorbell: the stream of the camera cannot be used, trying single pictures")
                    break
                await asyncio.sleep(1)
            while self.c.active and self.clock() < self.until:
                image = await camera.async_get_image(self.c.hass, config["camera"])
                await self.store(await self.c.hass.async_add_executor_job(convert, image.content, config))
                await asyncio.sleep(1)
        except (HomeAssistantError, OSError, ValueError) as err:
            _LOGGER.warning("Doorbell: no picture from the camera: %s", type(err).__name__)
        finally:
            self.picture = b""

    async def stream(self, source: str, config: dict) -> bool:
        """Read pictures until they are no longer needed. Tells whether there was one."""
        from homeassistant.components.ffmpeg import get_ffmpeg_manager
        process = await asyncio.create_subprocess_exec(
            get_ffmpeg_manager(self.c.hass).binary, *arguments(source, config), stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, limit=PICTURE_BYTES)
        received = False
        try:
            while self.needed(config):
                async with asyncio.timeout(START):
                    picture = await process.stdout.readexactly(PICTURE_BYTES)
                await self.store(picture)
                received = True
        except (asyncio.IncompleteReadError, TimeoutError):
            pass
        finally:
            if process.returncode is None:
                process.kill()
            await process.wait()
        return received

    async def store(self, picture: bytes) -> None:
        async with self.arrived:
            self.picture, self.number = picture, self.number % 255 + 1
            self.arrived.notify_all()
