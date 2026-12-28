"""Reads the stream of one camera while its pictures are needed, for the doorbell and the page "Kamera".

One ffmpeg process hands over finished pictures. If a camera has no usable stream, single pictures
are fetched instead. Pictures are kept in memory only, and only the last one.
"""
from __future__ import annotations

import asyncio
import logging
import time

from homeassistant.exceptions import HomeAssistantError

from .wake_word import NotReady

_LOGGER = logging.getLogger(__name__)
PICTURES_PER_SECOND = 4
START = 15.0                            # seconds a camera may need until its first picture
WAIT = 7.0                              # seconds a device waits for a new picture


def rgb565(pixels: bytes) -> bytes:
    """Colours as the display wants them, high byte first."""
    result = bytearray(len(pixels) // 3 * 2)
    red, green, blue = pixels[0::3], pixels[1::3], pixels[2::3]
    result[0::2] = bytes((r & 0xF8) | (g >> 5) for r, g in zip(red, green))
    result[1::2] = bytes(((g & 0x1C) << 3) | (b >> 3) for g, b in zip(green, blue))
    return bytes(result)


def ffmpeg_arguments(source: str, filters: str, pixel_format: str) -> list[str]:
    transport = ["-rtsp_transport", "tcp"] if source.startswith(("rtsp://", "rtsps://")) else []
    return ["-nostdin", "-loglevel", "quiet", *transport, "-i", source, "-an", "-vf", f"{filters},fps={PICTURES_PER_SECOND}",
            "-pix_fmt", pixel_format, "-f", "rawvideo", "pipe:1"]


class CameraReader:
    title = ""               # for the log
    picture_bytes = 0        # size of a finished picture

    def __init__(self, coordinator):
        self.c = coordinator
        self.clock = time.monotonic
        self.opened = float("-inf")          # time of the last attempt to open the camera
        self.task: asyncio.Task | None = None
        self.picture = b""
        self.number = 0                      # 1 to 255, changes with every picture
        self.arrived = asyncio.Condition()

    # Given by the user of the class

    def arguments(self, source: str) -> list[str]:
        """Arguments for ffmpeg, which writes pictures of the fixed size."""
        raise NotImplementedError

    def convert(self, image: bytes) -> bytes:
        """The same for a single picture, if a camera has no stream."""
        raise NotImplementedError

    def wanted(self) -> bool:
        """Whether somebody looks at the pictures."""
        raise NotImplementedError

    def needed(self) -> bool:
        """Whether the stream shall stay open."""
        return self.wanted()

    # Pictures

    def stop(self) -> None:
        if self.task:
            self.task.cancel()
            self.task = None
        self.picture = b""

    async def latest(self, number: int) -> tuple[int, bytes]:
        """The latest picture for a device that has shown the one with this number."""
        try:
            async with asyncio.timeout(WAIT), self.arrived:
                await self.arrived.wait_for(lambda: self.picture and self.number != number)
                return self.number, self.picture
        except TimeoutError as err:
            raise NotReady from err

    def watch(self, camera: str) -> None:
        if self.task and not self.task.done():
            return
        self.opened = self.clock()
        self.picture = b""
        self.task = self.c.hass.async_create_background_task(self.run(camera), "akudiko_camera")

    async def run(self, entity_id: str) -> None:
        from homeassistant.components import camera
        try:
            # Some addresses are valid only once, so an interrupted stream needs a new one.
            while self.c.active and self.needed() and (source := await camera.async_get_stream_source(self.c.hass, entity_id)):
                if not await self.stream(source):
                    # The address may contain a password, so it is not mentioned.
                    _LOGGER.warning("%s: the stream of the camera cannot be used, trying single pictures", self.title)
                    break
                await asyncio.sleep(1)
            while self.c.active and self.wanted():
                image = await camera.async_get_image(self.c.hass, entity_id)
                await self.store(await self.c.hass.async_add_executor_job(self.convert, image.content))
                await asyncio.sleep(1)
        except (HomeAssistantError, OSError, ValueError) as err:
            _LOGGER.warning("%s: no picture from the camera: %s", self.title, type(err).__name__)
        finally:
            self.picture = b""

    async def stream(self, source: str) -> bool:
        """Read pictures until they are no longer needed. Tells whether there was one."""
        from homeassistant.components.ffmpeg import get_ffmpeg_manager
        process = await asyncio.create_subprocess_exec(
            get_ffmpeg_manager(self.c.hass).binary, *self.arguments(source), stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, limit=self.picture_bytes)
        received = False
        try:
            while self.c.active and self.needed():
                async with asyncio.timeout(START):
                    picture = await process.stdout.readexactly(self.picture_bytes)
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
