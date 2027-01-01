"""Messages from one person to another, spoken by the AKUDIKO next to the one they are for.

A message waits while the person is not received or the night mode is on there. It expires
24 hours after it was sent, and it survives a restart of Home Assistant.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging
import re
from uuid import uuid4

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN, NIGHT_NAME, REMINDER_NAME
from .dodena.values import moment, plain
from .places import most_alike, plain as simple
from .policy import Denied
from .refusal import Refusal
from .spoken_times import spoken_times

_LOGGER = logging.getLogger(__name__)
STORE_VERSION, STORE_KEY = 1, f"{DOMAIN}.messages"
VALID = timedelta(hours=24)            # from sending on, whatever happens meanwhile
LATE = timedelta(minutes=5)            # from here on the time is named
MOST, LONGEST = 20, 500                # messages for one person, characters of a message
START_DELAY = 0.5                      # seconds; first the answer to the sender is spoken
ATTEMPTS = 3
NOTE = "NACHRICHT"                     # shown on the display instead of a time, see reminder_screen.h
# Different spellings of the same name, as the speech recognition mixes them up
SPELLINGS = (("ph", "f"), ("th", "t"), ("ck", "k"), ("c", "k"), ("y", "i"))


def store(hass) -> Store:
    return Store(hass, STORE_VERSION, STORE_KEY)


def sound(name: str) -> str:
    """Name in a spelling that is the same for "Philipp" and "Filip"."""
    text = simple(name)
    for written, spoken in SPELLINGS:
        text = text.replace(written, spoken)
    return re.sub(r"(.)\1", r"\1", text)


def cleaned(text: str) -> str:
    """Only characters that can be spoken."""
    return " ".join(re.sub(r"[^\w .,:;!?%°/&()+'–-]+", " ", text).split())[:LONGEST].strip(" ,:;")


class Messages:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.store = store(management.c.hass)
        self.items: list[dict] | None = None            # as stored
        self.lock = asyncio.Lock()
        self.speaking: set[str] = set()
        self.failures: dict[str, int] = {}
        self.notes: dict[str, dict[str, str]] = {}      # message -> device -> what its display shows

    async def load(self) -> list[dict]:
        if self.items is None:
            stored = await self.store.async_load() or {}
            # Another task may have been faster.
            if self.items is None:
                self.items = stored.get("messages", [])
        return self.items

    async def save(self) -> None:
        await self.store.async_save({"messages": self.items})

    # Sending; all answers are sentences for the user

    def recipient(self, name: str) -> str | None:
        """Known person with a beacon: by the title, the name or the first name, also in another spelling."""
        if found := self.m.calls.person(name):
            return found
        persons = self.m.calls.persons()
        found = [person for person in persons if sound(name) in (sound(person), sound(person.split()[0]))]
        return found[0] if len(found) == 1 else None

    def alike(self, name: str) -> str | None:
        """Person whose name was probably misheard."""
        names = {simple(part): person for person in self.m.calls.persons() for part in (person, person.split()[0])}
        found = most_alike(simple(name), names)
        return names[found] if found else None

    def unknown(self, name: str) -> Refusal:
        registered = [state.name for state in self.c.hass.states.async_all("person")
                      if simple(name) in (simple(state.name), simple(state.name.split()[0]))]
        if registered:
            return Refusal(f"Für {plain(registered[0])} ist in AKUDIKO kein Beacon eingetragen.", "KEIN BEACON")
        return Refusal(f"Ich kenne {plain(name)} nicht.", "UNBEKANNT")

    async def send(self, pod: str, person: str, text: str, reported: bool = False) -> str:
        """Take a message; "reported" is a clause that follows "dass"."""
        self.c.verify_origin(pod)
        content = cleaned(text)
        if not content:
            return "Was soll ich ausrichten?"
        items, name = await self.load(), self.first_name(person)
        if sum(item["person"] == person for item in items) >= MOST:
            return Refusal(f"Für {name} warten schon sehr viele Nachrichten.", "ZU VIELE")
        sender = self.m.personal_reminders.person(pod)
        # Whoever is next to the device is not always the one who speaks.
        items.append({"id": uuid4().hex, "person": person, "sender": sender if sender != person else None,
                      "text": content if reported else content[:1].upper() + content[1:], "reported": reported, "sent": dt_util.now().isoformat()})
        await self.save()
        self.c.hass.async_create_task(self.soon())
        target = self.target(person)
        if target is None:
            return f"{name} ist gerade nicht erreichbar. Ich sage es später, längstens 24 Stunden lang."
        if self.night(target):
            return f"Bei {name} ist der Night Mode an. Ich sage es danach, längstens 24 Stunden lang."
        return f"Ich sage es {name}."

    async def soon(self) -> None:
        await asyncio.sleep(START_DELAY)
        if self.c.active:
            await self.update()

    # Speaking

    @staticmethod
    def first_name(person: str) -> str:
        return plain(person).split()[0]

    def target(self, person: str) -> str | None:
        return self.m.calls.strongest(self.m.calls.persons().get(person, []))

    def night(self, pod: str) -> bool:
        return self.m.state(pod, "switch", NIGHT_NAME) == "on"

    async def update(self) -> None:
        async with self.lock:
            now = dt_util.now()
            expired = {item["id"] for item in await self.load()
                       if item["id"] not in self.speaking and now - datetime.fromisoformat(item["sent"]) >= VALID}
            if expired:
                await self.forget(expired)
            pods: dict[str, list[dict]] = {}
            for item in self.items:
                if item["id"] in self.speaking or (pod := self.target(item["person"])) is None:
                    continue
                if self.night(pod):
                    await self.show(pod, item)
                else:
                    pods.setdefault(pod, []).append(item)
            for pod, items in pods.items():
                # A busy device gets it as soon as it is free.
                satellite = self.m.greeting.satellite(pod)
                if satellite is None or not self.m.quiet(pod):
                    continue
                self.speaking.update(item["id"] for item in items)
                self.c.hass.async_create_task(self.speak(satellite, items, now))

    def announcement(self, items: list[dict], now: datetime) -> str:
        """Everything that is waiting at a device, person by person."""
        parts, addressed = [], None
        for item in sorted(items, key=lambda item: (item["person"], item["sent"])):
            if item["person"] != addressed:
                addressed = item["person"]
                parts.append(f"{self.m.personal_reminders.addressed(addressed)}.")
            sent, sender = datetime.fromisoformat(item["sent"]), item["sender"] and self.first_name(item["sender"])
            if now - sent > LATE:
                parts.append(f"Von {moment(sent)}.")
            if item["reported"]:
                parts.append(f"{f'{sender} lässt dir ausrichten' if sender else 'Ich soll dir ausrichten'}, dass {item['text']}")
            else:
                parts.append(f"Nachricht{f' von {sender}' if sender else ''}: {item['text']}")
            if parts[-1][-1] not in ".!?":
                parts[-1] += "."
        return " ".join(parts)

    async def speak(self, satellite: str, items: list[dict], now: datetime) -> None:
        """Announce and forget; after an error it is tried again a few times."""
        ids = {item["id"] for item in items}
        try:
            await self.c.hass.services.async_call("assist_satellite", "announce", {
                "entity_id": satellite, "message": spoken_times(self.announcement(items, now))}, blocking=True)
        except Exception as err:  # the other messages must not be lost because of this one
            _LOGGER.warning("A message could not be played: %s", type(err).__name__)
            for item_id in ids:
                self.failures[item_id] = self.failures.get(item_id, 0) + 1
            ids = {item_id for item_id in ids if self.failures[item_id] >= ATTEMPTS}
        finally:
            self.speaking.difference_update(item["id"] for item in items)
        if ids:
            await self.forget(ids)

    async def forget(self, ids: set[str]) -> None:
        self.items = [item for item in self.items if item["id"] not in ids]
        await self.save()
        for item_id in ids:
            self.failures.pop(item_id, None)
            for pod, note in self.notes.pop(item_id, {}).items():
                await self.withdraw(pod, note)

    # Display

    async def show(self, pod: str, item: dict) -> None:
        """During the night mode only the sender is shown, and only once at every device."""
        notes = self.notes.setdefault(item["id"], {})
        if pod in notes:
            return
        sender = self.first_name(item["sender"]) if item["sender"] else "jemandem"
        notes[pod] = await self.m.reminders.note(pod, dt_util.as_local(datetime.fromisoformat(item["sent"]) + VALID), NOTE, sender)

    async def withdraw(self, pod: str, note: str) -> None:
        """Remove a note from a display, unless something else is shown there by now."""
        if not note or self.m.state(pod, "text", REMINDER_NAME) != note:
            return
        try:
            await self.m.set_pod_entity(pod, "text", REMINDER_NAME, "set_value", value="")
        except (Denied, HomeAssistantError, TimeoutError):
            _LOGGER.debug("The note of a message could not be removed")
