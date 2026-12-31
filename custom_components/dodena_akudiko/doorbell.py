"""Doorbell: when a device has recognised its sound, all devices show the camera at the door.

The devices learn and recognise the sound themselves, see doorbell_sound.h of the firmware. The options
say which of them listen and which report; doorbell_patterns.py hands what one device has learnt to
the others, and doorbell_judge.py decides whether enough of them have heard the doorbell.
camera_reader.py reads the camera; every device fetches the latest picture over the encrypted
connection of wake_word.py as soon as it has shown the one before. It gets the whole picture, or
after a tap a section that fills the round display. Older devices only know the section.
Devices that have not heard the doorbell themselves play a sound twice, see doorbell_sound.py. Each of them
has its own choice of picture and sound, by day and in the quiet time.
"""
from __future__ import annotations

import asyncio
from functools import partial
import io
import logging

from homeassistant.util import dt as dt_util

from . import doorbell_sound
from .camera_reader import START, CameraReader, ffmpeg_arguments, rgb565
from .const import DOORBELL_NAME, DOORBELL_OPTION, NIGHT_NAME, PRIVATE_NAME
from .doorbell_judge import SHOWN, Judge, quiet, reports, share
from .doorbell_patterns import Patterns
from .doorbell_sentences import ALIKE, KEPT, NO_BELL, NOT_KEPT, NOTHING_RUNG, WRONG
from .policy import Denied
from .sentences import words
from .wake_word import COMPARISON, PHONE, PICTURE, SAMPLE, SOUND, TICKET

_LOGGER = logging.getLogger(__name__)
SIZE = 240                              # width and height of the display
WHOLE = 144                             # height at most of the whole picture; the frame needs the rest
SECTION_BYTES, WHOLE_BYTES = SIZE * SIZE * 2, SIZE * WHOLE * 2      # RGB565, high byte first
ASK_WHOLE, ASK_SOUND = b"\x01", b"\x02"         # contents of a request for the whole picture or the sound
DEFAULTS = {"camera": "", "seconds": 30, "x": 50, "y": 50, "zoom": 100, "keep_open": False, "tone": doorbell_sound.STANDARD,
            "listeners": None,          # devices that listen; None stands for all, also for those that come later
            "pattern": "",              # device whose pattern the others get, "" is the first one
            "least": "1",
            "quiet": False, "quiet_from": "22:00:00", "quiet_to": "06:00:00", "quiet_least": "2"}
# Until then a device may begin to play the sound, and the others may still take its end for the doorbell.
LATEST, ECHO = 4.0, 1.5
LEARNING = 600.0                        # seconds in which nobody reacts, if a device does not tell the end
MISTAKE = 300.0                         # seconds in which a ringing can be called a mistake
ANSWER = 4.0                            # seconds until a device has said whether it keeps the sound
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
        self.judge = Judge()
        self.patterns = Patterns(management)

    def clear(self) -> None:
        self.stop()
        self.until = float("-inf")

    async def update(self) -> None:
        """Keep the stream open if the administrator wants that."""
        config = self.settings()
        await self.patterns.update(self.listeners(config), config["pattern"])
        if config["camera"] and config["keep_open"] and self.clock() - self.opened >= RETRY:
            self.open(config)

    def settings(self) -> dict:
        return settings(self.c.options)

    def chosen(self, wanted: list[str] | None) -> list[str]:
        return [pod for pod in self.c.options.get("pods", {}) if wanted is None or pod in wanted]

    def listeners(self, config: dict) -> list[str]:
        return self.chosen(config["listeners"])

    def able(self, config: dict) -> int:
        """Number of devices that can hear the doorbell at the moment."""
        return sum(self.hears(pod) for pod in self.listeners(config))

    def hears(self, pod: str) -> bool:
        if self.m.state(pod, "switch", PRIVATE_NAME) == "on":
            return False                     # its microphone is off
        if found := self.patterns.known(pod):
            return found.able
        # Older firmware does not tell what it knows.
        return (self.m.state(pod, "event", DOORBELL_NAME) != "unavailable" and not self.patterns.supported(pod)
                and self.m.offers(pod, "event", DOORBELL_NAME))

    def tasks(self, config: dict, at_night: bool) -> dict[str, list[str]]:
        """What every device does now. One in night mode does what it would do in the quiet time."""
        pods = list(self.c.options.get("pods", {}))
        stored = self.c.options.get(DOORBELL_OPTION, {})
        by_day, by_night = reports(stored, pods, False), reports(stored, pods, True)
        dark = {pod for pod in pods if self.m.state(pod, "switch", NIGHT_NAME) == "on"}
        # Without a quiet time nobody has chosen what may be done at night.
        in_the_dark = by_night if config["quiet"] else dict.fromkeys(pods, [])
        return {pod: by_night[pod] if at_night else in_the_dark[pod] if pod in dark else by_day[pod] for pod in pods}

    async def ring(self, pod: str, test: bool = False, certain: bool = True) -> None:
        """A device has recognised the doorbell, or somebody wants to see the picture of the camera."""
        try:
            self.c.verify_origin(pod)
        except Denied:
            return
        now = self.clock()
        config = self.settings()
        size, pause, at_night = -1, 0.0, False
        if not test:
            self.learning.pop(pod, None)     # a device that learns does not report a ringing
            if pod not in self.listeners(config) or any(now < until for until in self.learning.values()):
                return
            if now < self.rest:
                return self.judge.joined(pod, certain)
            at_night = quiet(config, dt_util.now())
            if not self.judge.heard(pod, certain, config["quiet_least" if at_night else "least"], self.able(config)):
                return
            self.rest = now + LATEST         # another device hears the same ringing
            self.sound = await self.m.wake_word.run(doorbell_sound.load, config["tone"])
            size, pause = len(self.sound or b""), LATEST + 2 * doorbell_sound.seconds(self.sound) + ECHO
            self.rest = now + pause
        tasks = {pod: [SHOWN]} if test else {target: report for target, report in self.tasks(config, at_night).items() if report}
        if any(SHOWN in report for report in tasks.values()):
            self.until = max(self.until, now + config["seconds"] + START)
            if config["camera"]:
                self.open(config)
            else:
                _LOGGER.warning("Doorbell: no camera is chosen in the options of AKUDIKO")
        without_picture = {**config, "seconds": 0, "camera": ""}
        # A device that only listens must not take the sound of another one for the doorbell.
        audible = not test and any(map(share, tasks.values()))
        others = [target for target in self.listeners(config) if target not in tasks] if audible else []
        await asyncio.gather(
            *(self.show(target, config if SHOWN in report else without_picture, -1 if share(report) is None else size, pause,
                        share(report) or 100) for target, report in tasks.items()),
            *(self.show(target, without_picture, -1, pause) for target in others))

    def open(self, config: dict) -> None:
        """An open stream goes on; changed options end it, see "clear"."""
        self.config = config
        self.watch(config["camera"])

    async def show(self, pod: str, config: dict, size: int, pause: float, volume: int = 100) -> None:
        """Size of the sound: 0 is the ring tone of a call, -1 none. During the pause nobody listens for the doorbell.

        "volume" is the part of the usual one in percent. Without seconds there is no picture. The last value
        lets a device in night mode do this as well; it was chosen for the night.
        """
        wake_word = self.m.wake_word
        # Somebody is recording there, or registers an iPhone.
        busy = any(ticket.pod == pod and ticket.kind in (SAMPLE, COMPARISON, PHONE) for ticket in wake_word.tickets.values())
        if busy or not self.m.offers(pod, "event", DOORBELL_NAME):
            return
        info = f"{config['seconds']},{int(bool(config['camera']))},1,{size},{round(pause * 1000)},{volume},1"
        await wake_word.invite(pod, PICTURE, config["seconds"] + START, info, play=partial(self.fetch, pod))

    async def fetch(self, pod: str, number: int, content: bytes) -> bytes:
        """The sound, or the latest picture for a device that has shown the one with this number."""
        if content == ASK_SOUND:
            return self.sound or b""
        latest, picture = await self.latest(number)
        return bytes((latest,)) + (whole(picture) if content == ASK_WHOLE else picture[:SECTION_BYTES])

    # Learning

    async def learn(self, pod: str, begin: bool) -> None:
        """While a device learns the doorbell, the others shall neither react to it nor count it as too often."""
        self.learning.pop(pod, None)
        if begin:
            self.learning[pod] = self.clock() + LEARNING
        elif any(self.clock() < until for until in self.learning.values()):
            return
        order = f"silence,{round(LEARNING * 1000) if begin else 0}"
        await asyncio.gather(*(self.patterns.tell(other, order) for other in self.c.options.get("pods", {}) if other != pod))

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

    # Mistakes

    async def wrong(self, asking: str) -> str:
        """The last ringing was none. The devices that have heard it keep its sound as a counterexample.

        "k" if one of them did, "a" if it is too much like the doorbell, "n" if there was nothing. The
        view of the visitor ends everywhere.
        """
        self.c.verify_origin(asking)
        ringing, answers = self.judge.lately(MISTAKE), []
        if ringing is not None:
            ringing.wrong = True
            answers = await asyncio.gather(*(self.object(pod) for pod in ringing.heard))
            await asyncio.gather(*(self.patterns.tell(pod, "close") for pod in self.c.options.get("pods", {})))
        answer = next((letter for letter in "ka" if letter in answers), "n")
        await self.patterns.tell(asking, f"answer,{answer}")
        return answer

    async def answer(self, pod: str, text: str) -> str | None:
        """ "Das war nicht die Klingel"; None if the sentence is about something else."""
        said, lately = words(text), self.judge.lately(MISTAKE)
        if not NO_BELL.fullmatch(said) and not (lately and WRONG.fullmatch(said)):
            return None
        if lately is None:
            self.c.verify_origin(pod)
            return NOTHING_RUNG
        return {"k": KEPT, "a": ALIKE}.get(await self.wrong(pod), NOT_KEPT)

    async def objected(self, pod: str) -> None:
        """Somebody has touched "FALSCH"."""
        try:
            await self.wrong(pod)
        except Denied:
            return

    async def object(self, pod: str) -> str:
        """Let one device compare and keep the sound that it has heard last."""
        before = self.patterns.known(pod)
        if before is None or not await self.patterns.tell(pod, "wrong"):
            return "n"
        end = self.clock() + ANSWER
        while self.clock() < end:
            found = self.patterns.known(pod)
            if found and found.answers != before.answers:
                return found.answer
            await asyncio.sleep(.2)
        return "n"

    # Camera, see camera_reader.py

    def wanted(self) -> bool:
        return self.clock() < self.until

    def needed(self) -> bool:
        return self.config["keep_open"] or self.wanted()

    def arguments(self, source: str) -> list[str]:
        return arguments(source, self.config)

    def convert(self, image: bytes) -> bytes:
        return convert(image, self.config)
