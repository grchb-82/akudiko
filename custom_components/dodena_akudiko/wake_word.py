"""Wake word "Hey Akudiko": an own model for all devices, and recordings to train it.

Everything lies in the folder "dodena_akudiko" of the Home Assistant configuration.
The firmware contains a model. A device gets another one over an encrypted connection
of its own and keeps it in memory, so that a new model needs no flashing. Recordings are made only on the page
"Anlernen" of a device, arrive the same way and never leave Home Assistant. The page
"Filtertest" uses the same connection, see filter_comparison.py, and so do the
keys of iPhones, see phones.py, the pictures of the door and the sound of the doorbell, see doorbell.py, its
patterns, see doorbell_patterns.py, and the pictures of the page "Kamera", see cameras.py.
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from functools import partial
import hashlib
import json
import logging
from pathlib import Path
import re
import secrets
import shutil
import time
import wave

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from homeassistant.exceptions import HomeAssistantError

from .const import MODEL_NAME, TRANSFER_ACTION
from .doorbell_sound import MOST_BYTES
from .policy import Denied

_LOGGER = logging.getLogger(__name__)
FOLDER, RECORDINGS = "dodena_akudiko", "aufnahmen"
MODEL_FILES = ("hey_akudiko.json", "okay_akudiko.json")      # the second name is from version 0.3.1
MAX_MODEL = 256 * 1024
RETRY, REREAD = 60.0, 60.0              # seconds until a model is offered again, or the folder is read again
SESSION, TICKET = 900.0, 30.0           # seconds a device may send recordings, or fetch a model
PATIENCE = 10
# Layout of a transfer, see transfer.h.
MODEL, SAMPLE, COMPARISON, PLAYBACK, PHONE, KEYS, PICTURE, CAMERA, SOUND, PATTERN = (ord(letter) for letter in "MSCPIKBVDH")
HEADER, NONCE, TAG = 8, 12, 16
SITUATIONS = ("nah", "entfernt", "leise", "geraeusch")
MOST_PATTERN = 2048                     # bytes of a pattern of the doorbell
RATE, SHORTEST, LONGEST = 16000, 0.4, 3.0        # samples per second, seconds of a recording
MAX_RECORDINGS, MAX_PERSONS = 300, 8


class NotReady(Exception):
    """There is no answer yet; the device asks again."""


@dataclass(frozen=True)
class Model:
    data: bytes
    cutoff: int        # 0 to 255
    window: int
    arena: int

    @property
    def version(self) -> str:
        return hashlib.sha256(self.data + bytes((self.cutoff, self.window))).hexdigest()[:12]

    @property
    def info(self) -> str:
        return f"{self.version},{len(self.data)},{self.cutoff},{self.window},{self.arena}"


@dataclass
class Ticket:
    """Permission of one device for one purpose."""
    pod: str
    kind: int
    cipher: AESGCM
    until: float
    receive: Callable[[int, bytes], Awaitable[int]] | None = None       # gets number and content, returns the answer
    data: bytes | None = None                                           # model or keys to fetch
    play: Callable[[int, bytes], Awaitable[bytes]] | None = None        # returns a recording or a picture
    used: set[bytes] = field(default_factory=set)      # numbers of the requests, each is accepted once


def read_model(folder: Path) -> tuple[Model | None, str]:
    """Model as microwakeword.com and the microWakeWord trainers create it, and why there is none.

    Without a manifest nobody has installed a model, which is no problem.
    """
    source = next((path for name in MODEL_FILES if (path := folder / name).is_file()), None)
    if source is None:
        return None, ""
    try:
        manifest = json.loads(source.read_text("utf-8-sig"))
        micro = manifest["micro"]
        # Only a file next to the manifest, never another path or an address.
        source = folder / Path(str(manifest["model"]).replace("\\", "/")).name
        if source.stat().st_size > MAX_MODEL:
            raise ValueError("the model is too large")
        data = source.read_bytes()
        model = Model(data, round(float(micro["probability_cutoff"]) * 255), int(micro["sliding_window_size"]),
                      int(micro.get("tensor_arena_size") or 32000))
        if (manifest.get("version") != 2 or data[4:8] != b"TFL3" or int(micro.get("feature_step_size", 10)) != 10
                or not 0 < model.cutoff < 256 or not 0 < model.window <= 20 or not 8000 <= model.arena <= 200000):
            raise ValueError("no model of version 2 for 10 ms steps")
    except FileNotFoundError:
        return None, f"{source.name} is missing"
    except KeyError as err:
        return None, f"the manifest has no entry {err}"
    except (OSError, TypeError, ValueError) as err:
        return None, str(err)
    return model, ""


def person_folder(name: str) -> str:
    """Safe name of a folder for a person."""
    text = name.casefold().translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}))
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:40] or "person"


def count_recordings(folder: Path) -> dict[str, int]:
    base = folder / RECORDINGS
    return {entry.name: len(list(entry.glob("*.wav"))) for entry in sorted(base.iterdir()) if entry.is_dir()} if base.is_dir() else {}


def store(folder: Path, person: str, situation: int, sound: bytes) -> bool:
    """Save one recording as WAV file with 16 kHz, 16 bit and one channel."""
    target = folder / RECORDINGS / person_folder(person)
    target.mkdir(parents=True, exist_ok=True)
    numbers = [int(name.stem[:4]) for name in target.glob("[0-9][0-9][0-9][0-9]-*.wav")]
    if len(numbers) >= MAX_RECORDINGS:
        return False
    with wave.open(str(target / f"{max(numbers, default=0) + 1:04}-{SITUATIONS[situation]}.wav"), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(sound)
    return True


class WakeWord:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.clock = time.monotonic
        self.folder = Path(self.c.hass.config.path(FOLDER))
        self.model: Model | None = None
        self.problem = ""
        self.read_at: float | None = None
        self.offered: dict[str, tuple[str, float]] = {}       # device -> version and time of the last offer
        self.tickets: dict[str, Ticket] = {}                  # address of a device -> its permission
        self.server: asyncio.Server | None = None
        self.lock = asyncio.Lock()

    def clear(self) -> None:
        self.tickets.clear()
        if self.server:
            self.server.close()
            self.server = None

    async def run(self, function, *arguments):
        return await self.c.hass.async_add_executor_job(function, self.folder, *arguments)

    # Model

    async def update(self) -> None:
        """Offer the model to every device that does not have it yet."""
        now = self.clock()
        self.expire(now)
        pods = [pod for pod in self.c.options.get("pods", {}) if self.m.offers(pod, "sensor", MODEL_NAME)]
        if not pods:
            return
        if self.read_at is None or now - self.read_at >= REREAD:
            self.read_at = now
            self.model, problem = await self.run(read_model)
            if problem and problem != self.problem:
                _LOGGER.warning("The model of the wake word cannot be used: %s", problem)
            self.problem = problem
        for pod in pods:
            known = self.m.state(pod, "sensor", MODEL_NAME)
            version = self.model.version if self.model else ""
            last = self.offered.get(pod)
            if (not version or known in (version, "", "unknown", "unavailable") or not self.m.quiet(pod)
                    or last and last[0] == version and now - last[1] < RETRY or self.recording(pod)):
                continue
            self.offered[pod] = version, now
            await self.invite(pod, MODEL, TICKET, self.model.info, data=self.model.data)

    def recording(self, pod: str) -> bool:
        return any(ticket.pod == pod and ticket.kind != MODEL for ticket in self.tickets.values())

    def expected(self, pod: str) -> bool:
        """Whether a transfer of a device is still possible; a new one would replace it."""
        return any(ticket.pod == pod and ticket.until > self.clock() for ticket in self.tickets.values())

    # Recordings

    async def training(self, pod: str, begin: bool) -> None:
        """A device has opened or left the page for recordings."""
        self.revoke(pod)
        if not begin:
            return
        try:
            self.c.verify_origin(pod)
        except Denied:
            return
        names = list(self.m.calls.persons())
        # The person next to the device is offered first.
        closest = self.m.crew.closest(pod)
        first = (self.m.presence.person_name(closest) or closest) if closest else None
        names = sorted(names, key=lambda name: (name != first, name))[:MAX_PERSONS] or ["Gast"]
        counts = await self.run(count_recordings)
        rows = (f"{re.sub(r'[|,;]', ' ', name)[:20]}|{counts.get(person_folder(name), 0)}" for name in names)
        await self.invite(pod, SAMPLE, SESSION, ";".join(rows), partial(self.save, tuple(names)))

    # Connection

    async def invite(self, pod: str, kind: int, duration: float, info: str,
                     receive: Callable[[int, bytes], Awaitable[int]] | None = None,
                     play: Callable[[int, bytes], Awaitable[bytes]] | None = None, data: bytes | None = None) -> None:
        """Tell a device where it may connect to, with a key that only this device gets."""
        address = self.m.calls.address(pod)
        if address is None or self.m.pod_action(pod, TRANSFER_ACTION) is None:
            return
        try:
            port = await self.listen()
            host = await self.own_address(address)
            key = secrets.token_bytes(16)
            self.tickets[address] = Ticket(pod, kind, AESGCM(key), self.clock() + duration, receive, data, play)
            await self.m.run_pod_action(pod, TRANSFER_ACTION, kind=chr(kind), host=host, port=port, key=key.hex(), info=info)
        except (Denied, HomeAssistantError, OSError, TimeoutError) as err:
            self.tickets.pop(address, None)
            _LOGGER.warning("Transfer: a device could not be reached: %s", type(err).__name__)

    async def own_address(self, target: str) -> str:
        from homeassistant.components import network
        return await network.async_get_source_ip(self.c.hass, target)

    async def listen(self) -> int:
        """Open the port only while a device is expected."""
        async with self.lock:
            if self.server is None:
                self.server = await asyncio.start_server(self.connected, "0.0.0.0", 0)
            return self.server.sockets[0].getsockname()[1]

    def revoke(self, pod: str) -> None:
        """Accept nothing more from a device."""
        self.tickets = {address: ticket for address, ticket in self.tickets.items() if ticket.pod != pod}
        self.expire(self.clock())

    def expire(self, now: float) -> None:
        self.tickets = {address: ticket for address, ticket in self.tickets.items() if ticket.until > now}
        if self.server and not self.tickets:
            self.server.close()
            self.server = None

    async def connected(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        address = (writer.get_extra_info("peername") or ("",))[0]
        try:
            if ticket := self.tickets.get(address):
                async with asyncio.timeout(PATIENCE):
                    await self.serve(ticket, reader, writer)
        except NotReady:
            pass
        except (InvalidTag, OSError, EOFError, TimeoutError, ValueError) as err:
            _LOGGER.warning("Transfer from or to a device failed: %s %s", type(err).__name__, err)
        finally:
            writer.close()

    async def serve(self, ticket: Ticket, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """One transfer. Header and content are authenticated before anything is done with them."""
        header = await reader.readexactly(HEADER)
        kind, person, size = header[2], header[3], int.from_bytes(header[4:8])
        limit = {MODEL: 0, KEYS: 0, PICTURE: 1, PLAYBACK: 1, CAMERA: 3, PHONE: 16, SOUND: MOST_BYTES, PATTERN: MOST_PATTERN}.get(kind, int(LONGEST * RATE) * 2 + 1)
        permitted = ticket.play is not None and ticket.kind not in (PICTURE, CAMERA, PATTERN) if kind == PLAYBACK else kind == ticket.kind
        if header[:2] != b"AK" or not permitted or size > limit or ticket.until <= self.clock():
            raise ValueError("unexpected header")
        nonce = await reader.readexactly(NONCE)
        content = ticket.cipher.decrypt(nonce, await reader.readexactly(size + TAG), header)
        if nonce in ticket.used:
            raise ValueError("repeated request")
        ticket.used.add(nonce)
        if kind in (PLAYBACK, PICTURE, CAMERA, PATTERN):
            answer = await ticket.play(person, content)
        else:
            answer = ticket.data if ticket.data is not None else bytes((await ticket.receive(person, content),))
        reply = secrets.token_bytes(NONCE)
        # The nonce of the request belongs to the answer, so that no older answer can be repeated.
        writer.write(reply + ticket.cipher.encrypt(reply, answer, nonce[:HEADER]))
        await writer.drain()

    async def save(self, persons: tuple[str, ...], person: int, content: bytes) -> bool:
        situation, sound = content[0] if content else 255, content[1:]
        if (person >= len(persons) or situation >= len(SITUATIONS) or len(sound) % 2
                or not SHORTEST * RATE * 2 <= len(sound) <= LONGEST * RATE * 2):
            return False
        try:
            return await self.run(store, persons[person], situation, sound)
        except OSError as err:
            _LOGGER.warning("A recording could not be saved: %s", type(err).__name__)
            return False


def delete_recordings(folder: Path, persons: list[str]) -> None:
    """Remove the recordings of the named folders, and nothing else."""
    for person in persons:
        if person == person_folder(person):
            shutil.rmtree(folder / RECORDINGS / person, ignore_errors=True)
