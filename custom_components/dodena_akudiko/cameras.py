"""Cameras for the page "Kamera" of the displays.

A device tells when its page is open. It then gets the names of its cameras and a key, and fetches
picture after picture over the encrypted connection of wake_word.py. With every request it names the
camera and the size it needs. A camera is read only while somebody looks at it, see camera_reader.py.
"""
from __future__ import annotations

from functools import partial
import io

from .camera_reader import CameraReader, ffmpeg_arguments, rgb565
from .const import CAMERA_VIEW_NAME, CAMERAS_OPTION, DOORBELL_OPTION
from .location import clean
from .places import most_alike, plain
from .policy import Denied
from .wake_word import CAMERA, PICTURE, SESSION, TICKET

WIDTH, HEIGHT = 326, 240               # what is read of a camera: a bit more than any display section shows
SMALLEST, LARGEST = 100, 240           # width and height a device may ask for
LINGER = 10.0                          # seconds a camera is read after the last request
PRECEDENCE = 5.0                       # seconds in which a device may first fetch something else
MOST, NAME_LENGTH = 8, 12              # cameras of a device, characters of a name on the display
DEFAULTS = {"x": 50, "y": 50, "zoom": 100}
DOOR = "Haustür"
OPEN = "offen"


def cameras(options: dict) -> dict[str, dict]:
    """Entity -> name, section and devices; the camera of the doorbell belongs to them from the start."""
    doorbell, stored = options.get(DOORBELL_OPTION, {}), options.get(CAMERAS_OPTION, {})
    door = doorbell.get("camera")
    section = {key: doorbell.get(key, value) for key, value in DEFAULTS.items()}
    first = {door: {"name": DOOR, **section, "pods": list(options.get("pods", {}))}} if door and door not in stored else {}
    return first | {entity: DEFAULTS | config for entity, config in sorted(
        stored.items(), key=lambda item: (item[0] != door, item[1]["name"].casefold()))}


def filters(config: dict) -> str:
    """Section of the picture in the proportions of WIDTH and HEIGHT."""
    height = f"min(ih,iw*{HEIGHT}/{WIDTH})*100/{int(config['zoom'])}"
    return (f"crop=w='{height}*{WIDTH}/{HEIGHT}':h='{height}':x='(iw-ow)*{int(config['x'])}/100':"
            f"y='(ih-oh)*{int(config['y'])}/100',scale={WIDTH}:{HEIGHT}")


def section(size: tuple[int, int], width: float, height: float, config: dict) -> tuple[float, float, float, float]:
    """Largest part of a picture with these proportions, at the chosen place."""
    scale = min(size[0] / width, size[1] / height)
    left = (size[0] - width * scale) * config["x"] / 100
    top = (size[1] - height * scale) * config["y"] / 100
    return left, top, left + width * scale, top + height * scale


def fit(picture: bytes, width: int, height: int, config: dict) -> bytes:
    """Section of a finished picture in the size and the colours of a display."""
    from PIL import Image
    image = Image.frombytes("RGB", (WIDTH, HEIGHT), picture)
    return rgb565(image.resize((width, height), box=section(image.size, width, height, config)).tobytes())


class Camera(CameraReader):
    title = "Camera page"
    picture_bytes = WIDTH * HEIGHT * 3

    def __init__(self, coordinator, config: dict):
        super().__init__(coordinator)
        self.config = config
        self.asked = float("-inf")       # time of the last request

    def wanted(self) -> bool:
        return self.clock() - self.asked < LINGER

    def arguments(self, source: str) -> list[str]:
        return ffmpeg_arguments(source, filters(self.config), "rgb24")

    def convert(self, image: bytes) -> bytes:
        from PIL import Image
        with Image.open(io.BytesIO(image)) as opened:
            zoom = self.config["zoom"] / 100
            left, top, right, bottom = section(opened.size, WIDTH, HEIGHT, self.config)
            width, height = (right - left) / zoom, (bottom - top) / zoom
            left = (opened.width - width) * self.config["x"] / 100
            top = (opened.height - height) * self.config["y"] / 100
            return opened.convert("RGB").resize((WIDTH, HEIGHT), box=(left, top, left + width, top + height)).tobytes()


class Cameras:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.readers: dict[str, Camera] = {}

    def clear(self) -> None:
        for reader in self.readers.values():
            reader.stop()
        self.readers.clear()

    def of(self, pod: str) -> dict[str, dict]:
        """Existing cameras that this device may show."""
        found = {entity: config for entity, config in cameras(self.c.options).items()
                 if pod in config["pods"] and self.c.hass.states.get(entity)}
        return dict(list(found.items())[:MOST])

    def number(self, pod: str, name: str) -> int | None:
        """Place of a camera by its spoken name."""
        names = [plain(config["name"]) for config in self.of(pod).values()]
        wanted = plain(name)
        wanted = wanted if wanted in names else most_alike(wanted, names)
        return names.index(wanted) if wanted else None

    def opened(self, pod: str) -> bool:
        return self.m.state(pod, "sensor", CAMERA_VIEW_NAME) == OPEN

    def invited(self, pod: str) -> bool:
        return any(ticket.pod == pod and ticket.kind == CAMERA and ticket.until > self.m.wake_word.clock()
                   for ticket in self.m.wake_word.tickets.values())

    def occupied(self, pod: str) -> bool:
        """A new key replaces the present one: the doorbell comes first, and so does a model that was just offered."""
        now = self.m.wake_word.clock()
        return any(ticket.pod == pod and ticket.until > now + (0 if ticket.kind == PICTURE else TICKET - PRECEDENCE)
                   for ticket in self.m.wake_word.tickets.values() if ticket.kind != CAMERA)

    async def update(self) -> None:
        """Also a device that has missed its key, or lost it with changed options, gets one."""
        for pod in self.c.options.get("pods", {}):
            if self.opened(pod) and not self.invited(pod) and not self.occupied(pod):
                await self.invite(pod)
        for entity in [entity for entity, reader in self.readers.items() if not reader.wanted()]:
            self.readers.pop(entity).stop()

    async def changed(self, pod: str) -> None:
        """The page of a device was opened or left."""
        if self.opened(pod):
            await self.invite(pod)
        elif self.invited(pod):
            self.m.wake_word.revoke(pod)

    async def invite(self, pod: str) -> None:
        try:
            self.c.verify_origin(pod)
        except Denied:
            return
        names = ";".join(clean(config["name"], NAME_LENGTH) for config in self.of(pod).values())
        await self.m.wake_word.invite(pod, CAMERA, SESSION, names, play=partial(self.fetch, pod))

    async def fetch(self, pod: str, number: int, content: bytes) -> bytes:
        """Picture after the one with this number; "content" is camera, width and height."""
        self.c.verify_origin(pod)
        found = list(self.of(pod).items())
        if len(content) != 3 or content[0] >= len(found) or not all(SMALLEST <= size <= LARGEST for size in content[1:]):
            raise ValueError("unknown camera or size")
        entity, config = found[content[0]]
        reader = self.readers.setdefault(entity, Camera(self.c, config))
        reader.asked = reader.clock()
        reader.watch(entity)
        latest, picture = await reader.latest(number)
        reader.asked = reader.clock()
        return bytes((latest,)) + await self.c.hass.async_add_executor_job(fit, picture, *content[1:], config)
