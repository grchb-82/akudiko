"""Reminders that somebody has asked for: at a time, or as soon as something happens.

Every reminder is announced once, at the AKUDIKO next to the person who asked for it. It waits while this person
is not at home, and it survives a restart of Home Assistant.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging
import re
import time
from uuid import uuid4

from homeassistant.core import State
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .conditions import CHANGE, STATE, Conditions
from .const import DOMAIN
from .dodena.values import duration, listing, moment, plain, words
from .greeting import TITLES
from .refusal import Refusal
from .reminder_sentences import Order, completed, reminder_order, spoken, without_reason
from .sentences import first_sentence, is_question
from .talk import ends

_LOGGER = logging.getLogger(__name__)
STORE_VERSION, STORE_KEY = 1, f"{DOMAIN}.reminders"
MOST = 30                              # reminders of one person
FARTHEST = timedelta(days=366)
KEEP = timedelta(days=30)              # for somebody who does not come home
LATE = timedelta(minutes=5)            # from here on the time is named
SHOWN = timedelta(minutes=10)          # on the display after the announcement
UNHEARD = 60.0                         # seconds without reception until the asked device speaks
ATTEMPTS = 3
OVER = "Diese Uhrzeit ist schon vorbei."
NO_TIMER = "Es läuft kein Timer."
ANSWER_WITHIN = 60.0                   # seconds for what was missing in a sentence
MOST_NAMED = 5                         # in one sentence


def store(hass) -> Store:
    return Store(hass, STORE_VERSION, STORE_KEY)


def linked(about: str) -> tuple[str, str]:
    """Part before and after "erinnern": ("an die Pizza", "") or ("daran", ", den Müll rauszubringen")."""
    if match := re.match(r"daran,? (.+)", about, re.IGNORECASE):
        return "daran", f", {match[1]}"
    if re.match(r"dass ", about, re.IGNORECASE):
        return "daran", f", {about}"
    return (about, "") if re.match(r"(?:ans?|am) ", about, re.IGNORECASE) else ("", f": {about}")


class PersonalReminders:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.clock = time.monotonic
        self.conditions = Conditions(management)
        self.store = store(management.c.hass)
        self.items: list[dict] | None = None        # as stored
        self.unsaved = False                        # a reminder has become due since the last check
        self.lock = asyncio.Lock()
        self.speaking: set[str] = set()
        self.failures: dict[str, int] = {}
        self.unheard: dict[str, float] = {}         # reminder -> since when the person at home is not received
        self.unfinished: dict[str, tuple[str, str, float]] = {}   # device -> sentence, question about it and end

    async def load(self) -> list[dict]:
        if self.items is None:
            stored = await self.store.async_load() or {}
            # Another task may have been faster.
            if self.items is None:
                self.items = stored.get("reminders", [])
        return self.items

    async def save(self) -> None:
        await self.store.async_save({"reminders": self.items})

    def person(self, pod: str) -> str | None:
        """Name of the person at a device."""
        label = self.m.crew.closest(pod)
        return (self.m.presence.person_name(label) or label) if label else None

    async def own(self, pod: str) -> list[dict]:
        """Reminders of the person at a device, or those made there by somebody unknown."""
        self.c.verify_origin(pod)
        return await self.of(self.person(pod), pod)

    async def of(self, person: str | None, pod: str) -> list[dict]:
        found = [item for item in await self.load() if item["person"] == person and (person or item["pod"] == pod)]
        return sorted(found, key=lambda item: (item["due"] is None, item["due"] or ""))

    async def made(self, pod: str) -> list[dict]:
        """Reminders that the person at a device has made for somebody else."""
        person = self.person(pod)
        return [item for item in await self.load() if person and item.get("by") == person and item["person"] != person]

    # Requests; all answers are sentences for the user

    def order(self, pod: str, text: str, now: datetime) -> Order | None:
        """Order of a sentence, also of one that answers the question about a part that was missing."""
        before, question, until = self.unfinished.pop(pod, ("", "", 0.0))
        text = first_sentence(text) or text       # what others say in the room is nothing to be reminded of
        order = reminder_order(text, now)
        asked = before and order is None and self.clock() < until and self.m.talk.answers.get(pod) == question
        if asked and (order := without_reason(before, text, now)) is None and not ends(text) and not is_question(text):
            text = completed(before, text)
            order = reminder_order(text, now)
        if order and order.person and self.m.calls.person(order.person) is None:
            return None                     # nobody with a beacon; the language model knows more words
        if order and order.operation == "ask":
            self.unfinished[pod] = spoken(text), order.question, self.clock() + ANSWER_WITHIN
        return order

    async def start_timer(self, pod: str, due: datetime) -> str:
        answer = await self.add(pod, "", due)
        timer = isinstance(answer, Refusal) or answer == OVER
        return answer if timer else f"Der Timer läuft {self.remaining(due, dt_util.now())}."

    async def add(self, pod: str, about: str, due: datetime | None = None, condition: dict | None = None, name: str = "") -> str:
        """Remind the person at a device, or the one with this name."""
        self.c.verify_origin(pod)
        asking = self.person(pod)
        person = self.m.calls.person(name) if name else asking
        if name and person is None:
            return Refusal(f"Ich kenne {plain(name).title()} nicht.", "UNBEKANNT")
        own = await self.of(person, pod)
        now = dt_util.now()
        if due is not None and not now < due <= now + FARTHEST:
            return OVER if due <= now else "So weit im Voraus kann ich nicht erinnern."
        if len(own) >= MOST:
            return Refusal(f"{'Du hast' if person == asking else f'{self.first_name(person)} hat'} schon sehr viele Erinnerungen. "
                           "Lösche bitte zuerst eine.", "ZU VIELE")
        item = {"id": uuid4().hex, "person": person, "by": asking, "pod": pod, "about": plain(about, 120).rstrip(".,"),
                "due": due.isoformat() if due else None, "condition": condition, "ready": None, "news": ""}
        if condition and self.conditions.already(condition):
            return f"Das ist schon so. {self.conditions.news(condition)}"
        self.items.append(item)
        await self.save()
        return self.confirmation(item, now)

    async def list(self, pod: str) -> str:
        own = await self.own(pod)
        if not own:
            return "Du hast keine offenen Erinnerungen."
        lines = [self.line(item) for item in own]
        return (f"Du hast eine Erinnerung: {lines[0]}." if len(own) == 1 else
                f"Du hast {len(own)} Erinnerungen: {'; '.join(lines)}.")

    async def delete(self, pod: str, about: str, everything: bool = False) -> str:
        own, wanted = await self.own(pod), words(about)
        if not everything:
            own += await self.made(pod)
        found = own if everything else [item for item in own if all(word in self.searched(item) for word in wanted)]
        if not found:
            return "Diese Erinnerung finde ich nicht." if own else "Du hast keine offenen Erinnerungen."
        if len(found) > 1 and not everything:
            return f"Welche davon? {listing([self.line(item) for item in found[:MOST_NAMED]], 'oder')}."
        return await self.dropped(found)

    async def dropped(self, found: list[dict]) -> str:
        """Forget reminders and say which ones they were."""
        await self.forget({item["id"] for item in found})
        lines = [self.line(item) for item in found]
        if len(found) == 1:
            return f"{lines[0]} gelöscht." if self.is_timer(found[0]) else f"Gelöscht: Erinnerung {lines[0]}."
        return f"Gelöscht: {'; '.join(lines)}." if len(found) <= MOST_NAMED else f"{len(found)} Erinnerungen gelöscht."

    # Timers: reminders at a time that name nothing

    @staticmethod
    def is_timer(item: dict) -> bool:
        return item["due"] is not None and not item["about"]

    async def running(self, pod: str) -> list[dict]:
        return [item for item in await self.own(pod) if self.is_timer(item) and item["ready"] is None]

    async def timers(self, pod: str) -> str:
        """How long the timers still run."""
        now, found = dt_util.now(), await self.running(pod)
        if not found:
            others = [self.line(item) for item in await self.own(pod)]
            return f"{NO_TIMER[:-1]}, aber eine Erinnerung ist offen: {others[0]}." if len(others) == 1 else NO_TIMER
        lines = [self.remaining(datetime.fromisoformat(item["due"]), now) for item in found[:MOST_NAMED]]
        return f"Der Timer läuft {lines[0]}." if len(found) == 1 else f"Es laufen {len(found)} Timer: {'; '.join(lines)}."

    @staticmethod
    def remaining(due: datetime, now: datetime) -> str:
        """For example "noch 19 Minuten, bis 12:06 Uhr"."""
        seconds = max(0, round((due - now).total_seconds()))
        rest = f"{seconds} Sekunden" if seconds < 60 else duration(seconds / 60)
        return f"noch {rest}, bis {moment(due).removeprefix('heute um ')}"

    async def stop_timer(self, pod: str, everything: bool) -> str:
        found = await self.running(pod)
        if not found:
            return NO_TIMER
        if len(found) > 1 and not everything:
            return f"Welchen davon? {listing([self.line(item) for item in found[:MOST_NAMED]], 'oder')}?"
        return await self.dropped(found)

    async def forget(self, ids: set[str]) -> None:
        self.items = [item for item in self.items if item["id"] not in ids]
        for item_id in ids:
            for notes in (self.failures, self.unheard, self.conditions.beyond):
                notes.pop(item_id, None)
        await self.save()

    # Words

    def confirmation(self, item: dict, now: datetime) -> str:
        whom = "dich" if item["person"] == item["by"] else self.first_name(item["person"])
        if item["condition"] is not None:
            clause = f"sobald {self.conditions.clause(item['condition'])}"
            if not item["about"]:
                return f"Ich sage {'dir' if whom == 'dich' else whom} Bescheid, {clause}."
            before, after = linked(item["about"])
            return f"Ich erinnere {whom}{f' {before}' if before else ''}{after}, {clause}."
        due = datetime.fromisoformat(item["due"])
        seconds = round((due - now).total_seconds())
        when = f"in {seconds} Sekunden" if seconds < 60 else moment(due).removeprefix("heute ")
        before, after = linked(item["about"]) if item["about"] else ("", "")
        return f"Ich erinnere {whom} {when}{f' {before}' if before else ''}{after}."

    def line(self, item: dict) -> str:
        """Short description, for example "heute um 18:00 Uhr an die Pizza" or "Timer für 12:06 Uhr"."""
        if self.is_timer(item):
            return f"Timer für {moment(datetime.fromisoformat(item['due'])).removeprefix('heute um ')}"
        when = (f"sobald {self.conditions.clause(item['condition'])}" if item["condition"] is not None
                else moment(datetime.fromisoformat(item["due"])))
        return f"{when} {item['about']}".strip()

    def searched(self, item: dict) -> str:
        """Everything a reminder can be called when somebody wants to delete it."""
        when = f" {moment(datetime.fromisoformat(item['due']))}" if item["due"] else ""
        return f"{self.line(item)}{when}".casefold()

    def announcement(self, item: dict, now: datetime) -> str:
        ready = datetime.fromisoformat(item["ready"])
        parts = [f"{self.addressed(item['person'])}." if item["person"] else "",
                 f"Von {moment(ready)}." if now - ready > LATE else "", item["news"]]
        if item["about"]:
            before, after = linked(item["about"])
            parts.append(f"Ich soll dich {before} erinnern{after}." if before else f"Erinnerung{after}.")
        elif not item["news"]:
            parts.append("Du wolltest erinnert werden.")
        return " ".join(part for part in parts if part)

    def addressed(self, person: str) -> str:
        """Title of the captain and of Number One, otherwise the first name."""
        labels = set(self.m.calls.persons().get(person, []))
        title = next((title for rank, title in TITLES.items() if labels & self.m.crew.members((rank,))), None)
        return title or self.first_name(person)

    @staticmethod
    def first_name(person: str) -> str:
        return plain(person).split()[0]

    # Time and events

    def state_changed(self, state: State) -> None:
        """A door can be open for less time than there is between two checks."""
        waiting = [item for item in self.items or [] if item["ready"] is None and (condition := item["condition"])
                   and condition.get("entity_id") == state.entity_id and condition["kind"] in (STATE, CHANGE)]
        if any([self.check(item, state) for item in waiting]):
            self.c.hass.async_create_task(self.update())

    def check(self, item: dict, state: State | None = None) -> bool:
        """Note when a reminder has become due."""
        condition = item["condition"]
        if condition is None:
            if datetime.fromisoformat(item["due"]) > dt_util.now():
                return False
            item["ready"], self.unsaved = item["due"], True
            return True
        if not self.conditions.met(item["id"], condition, state):
            return False
        item["ready"], item["news"], self.unsaved = dt_util.now().isoformat(), self.conditions.news(condition), True
        return True

    async def update(self) -> None:
        async with self.lock:
            before = repr(await self.load())
            for item in self.items:
                if item["ready"] is None:
                    self.check(item)
            now = dt_util.now()
            self.items = [item for item in self.items
                          if item["ready"] is None or now - datetime.fromisoformat(item["ready"]) <= KEEP]
            if self.unsaved or repr(self.items) != before:
                self.unsaved = False
                await self.save()
            self.deliver(now)

    def place(self, item: dict) -> str | None:
        """Device that speaks; None while the person is away or was only not received for a moment."""
        pods, asked = self.c.options.get("pods", {}), item["pod"]
        asked = asked if asked in pods else None
        if item["person"] is None:
            return asked
        if pod := self.m.calls.strongest(self.m.calls.persons().get(item["person"], [])):
            self.unheard.pop(item["id"], None)
            return pod
        if self.conditions.home(item["person"]) is False:
            self.unheard.pop(item["id"], None)
            return None
        return asked if self.clock() - self.unheard.setdefault(item["id"], self.clock()) >= UNHEARD else None

    def deliver(self, now: datetime) -> None:
        """Speak what is due; a busy device gets it as soon as it is free."""
        pods: dict[str, list[dict]] = {}
        for item in self.items:
            if item["ready"] is None or item["id"] in self.speaking or (pod := self.place(item)) is None:
                continue
            entity_id = (item["condition"] or {}).get("entity_id")
            if entity_id and not self.conditions.readable_at(pod, entity_id):
                # In another room nobody may hear it; without a release it stays unspoken.
                if pod == item["pod"] or not self.conditions.readable_at(pod := item["pod"], entity_id):
                    continue
            pods.setdefault(pod, []).append(item)
        for pod, items in pods.items():
            satellite = self.m.greeting.satellite(pod)
            if satellite is None or not self.m.quiet(pod):
                continue
            self.speaking.update(item["id"] for item in items)
            self.c.hass.async_create_task(self.speak(pod, satellite, items, now))

    async def speak(self, pod: str, satellite: str, items: list[dict], now: datetime) -> None:
        """Announce and forget; after an error it is tried again a few times."""
        ids = {item["id"] for item in items}
        try:
            for item in items:
                text = item["about"] or item["news"] or "Erinnerung"
                await self.m.reminders.note(pod, now + SHOWN, f"{datetime.fromisoformat(item['ready']):%H:%M}",
                                            re.sub(r"^(?:ans?|am|daran,?) ", "", text, flags=re.IGNORECASE))
            await self.c.hass.services.async_call("assist_satellite", "announce", {
                "entity_id": satellite, "message": self.m.spoken(" ".join(self.announcement(item, now) for item in items))}, blocking=True)
        except Exception as err:  # the other reminders must not be lost because of this one
            _LOGGER.warning("A reminder could not be played: %s", type(err).__name__)
            for item_id in ids:
                self.failures[item_id] = self.failures.get(item_id, 0) + 1
            ids = {item_id for item_id in ids if self.failures[item_id] >= ATTEMPTS}
        finally:
            self.speaking.difference_update(item["id"] for item in items)
        if ids:
            await self.forget(ids)
