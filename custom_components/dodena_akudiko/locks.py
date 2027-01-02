"""Locks, gates and the front door by voice: only for the captain and Number One, and never without the code.

The language model has no part in this. Only what the administrator has chosen can be moved, every command needs the
spoken code again, and before something opens AKUDIKO asks once more. Whoever was chosen for it gets a message.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging
import re
import time

from homeassistant.components import persistent_notification
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from . import voice_log
from .const import LOCKS_OPTION, SECURED_COVERS
from .dodena.values import MISSING, listing, plain
from .refusal import REQUIRED, Refusal
from .scope import akin, name_words
from .sentences import is_question, words

_LOGGER = logging.getLogger(__name__)
QUESTION = "Wirklich öffnen?"
CONFIRM_WITHIN = 30.0
TIMEOUT = 20                 # seconds; a lock with Bluetooth is slow
CAN_OPEN = 1                 # LockEntityFeature.OPEN: the door springs open
UNAVAILABLE = ("{} ist gerade nicht erreichbar.", "NICHT ERREICHBAR")
FAILED = ("{} hat den Befehl nicht angenommen.", "NICHT ANGENOMMEN")
UNSURE = "Es ist unklar, ob das geklappt hat. Bitte nachsehen."

NAME = r"(?:(?:die|das|den|der) )?(?P<name>.+?)"
ASK = r"(?:(?:kannst|könntest) du )?"
OPENING = tuple(re.compile(rf"{ASK}{pattern}") for pattern in (
    rf"(?:schliesse?|sperre?|mache?) {NAME} auf", rf"(?:öffne|entriegle|entriegele?|entsperre?) {NAME}",
    rf"{NAME} (?:aufschliessen|aufsperren|aufmachen|öffnen|entriegeln|entsperren|auf)"))
CLOSING = tuple(re.compile(rf"{ASK}{pattern}") for pattern in (
    rf"(?:schliesse?|sperre?|mache?) {NAME} (?:ab|zu)", rf"(?:schliesse?|verriegle|verriegele?) {NAME}",
    rf"{NAME} (?:abschliessen|zuschliessen|absperren|zusperren|zumachen|schliessen|verriegeln|ab|zu)"))
# These words name the one lock or gate if there is only one.
GENERIC = {"lock": {"tür", "türe", "haustür", "haustüre", "schloss", "türschloss"}, "cover": {"tor"}}


UNLATCH = re.compile(r"\b(?:öffnen?|aufmachen|mache?)\b")      # "aufschliessen" only unlocks


def lock_command(text: str) -> tuple[bool, list[str]] | None:
    """Whether something shall be opened, and the words that may name it; whether it is a lock is decided later."""
    sentence = words(text)
    if is_question(text):
        return None                       # "Ist die Haustür auf?"
    for opens, patterns in (True, OPENING), (False, CLOSING):
        for pattern in patterns:
            if match := pattern.fullmatch(sentence):
                return opens, match["name"].replace("-", " ").split()
    return None


@dataclass(frozen=True)
class Proposal:
    entity_id: str
    person: str
    until: float
    unlatch: bool                # the door shall spring open, if the lock can do that


class Locks:
    question = QUESTION
    declined = "Es bleibt zu."

    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.clock = time.monotonic
        self.open: dict[str, Proposal] = {}          # device -> what opens after a yes

    @property
    def options(self) -> dict:
        return self.c.options.get(LOCKS_OPTION, {})

    def released(self) -> list[str]:
        """Chosen locks and gates that still exist and are of such a kind."""
        return [entity_id for entity_id in self.options.get("entities", [])
                if (state := self.c.hass.states.get(entity_id)) and secured(state) and entity_id not in self.c.options.get("blocked_entities", [])]

    def meant(self, spoken: list[str]) -> list[str]:
        """Released locks and gates that are called like this."""
        registry, released = er.async_get(self.c.hass), self.released()

        def known(entity_id: str) -> set[str]:
            entity = registry.async_get(entity_id)
            names = [self.name(entity_id)] + [alias for alias in (entity.aliases if entity else ()) if isinstance(alias, str)]
            return set().union(*(name_words(name.replace("ß", "ss")) for name in names))
        found = [entity_id for entity_id in released if all(any(akin(word, part) for part in known(entity_id)) for word in spoken)]
        if not found and len(spoken) == 1:
            found = [entity_id for entity_id in released if spoken[0] in GENERIC[entity_id.partition(".")[0]]]
            found = found if len(found) == 1 else []
        return found

    def name(self, entity_id: str) -> str:
        return plain(self.c.hass.states.get(entity_id).name, 60)

    async def answer(self, pod: str, text: str) -> str | None:
        """Carry out a command or ask before opening; None if the sentence is about something else."""
        if not self.released() or (command := lock_command(text)) is None or not (found := self.meant(command[1])):
            return None
        self.c.verify_origin(pod)
        if problem := self.m.crew.forbidden(pod):
            return problem
        if len(found) > 1:
            return f"Das ist nicht eindeutig: {listing([self.name(entity_id) for entity_id in found], 'oder')}. Nenne bitte den ganzen Namen."
        codes, entity_id = self.m.codes, found[0]
        if not codes.use_for_lock(pod):
            # Also shortly after another command: every time the code is needed again.
            return REQUIRED if codes.has_code(pod) else codes.gate(pod)
        if self.c.hass.states.get(entity_id).state in MISSING:
            return Refusal(UNAVAILABLE[0].format(self.name(entity_id)), UNAVAILABLE[1])
        if command[0]:
            self.open[pod] = Proposal(entity_id, codes.granted(pod), self.clock() + CONFIRM_WITHIN,
                                      UNLATCH.search(words(text)) is not None)
            return f"{self.name(entity_id)}. {QUESTION}"
        return await self.move(pod, entity_id, opens=False)

    # Yes or no before something opens

    def pending(self, pod: str | None) -> bool:
        return pod in self.open and self.clock() < self.open[pod].until

    def discard(self, pod: str) -> None:
        self.open.pop(pod, None)

    async def confirm(self, pod: str) -> str:
        """Checks everything again, because somebody else may be closer now."""
        proposal = self.open.pop(pod)
        if problem := self.m.crew.forbidden(pod):
            return problem
        if self.m.codes.granted(pod) != proposal.person or proposal.entity_id not in self.released():
            return REQUIRED
        reply = await self.move(pod, proposal.entity_id, opens=True, unlatch=proposal.unlatch)
        await self.report(pod, proposal)
        return reply

    async def move(self, pod: str, entity_id: str, *, opens: bool, unlatch: bool = False) -> str:
        self.c.verify_origin(pod)
        state, name = self.c.hass.states.get(entity_id), self.name(entity_id)
        domain = state.domain
        if domain == "cover":
            service, done = ("open_cover", "geöffnet") if opens else ("close_cover", "geschlossen")
        elif not opens:
            service, done = "lock", "abgeschlossen"
        elif unlatch and int(state.attributes.get("supported_features") or 0) & CAN_OPEN:
            service, done = "open", "geöffnet"
        else:
            service, done = "unlock", "aufgeschlossen"
        voice_log.write(self.c, pod, f"{name} wird nach Autorisierung {done}")
        try:
            async with asyncio.timeout(TIMEOUT):
                await self.c.hass.services.async_call(domain, service, {"entity_id": entity_id}, blocking=True)
        except TimeoutError:
            return UNSURE
        except (HomeAssistantError, ValueError) as err:
            # Without the message, because it can contain the code of the lock.
            _LOGGER.warning("A lock or gate did not accept a command: %s", type(err).__name__)
            return Refusal(FAILED[0].format(name), FAILED[1])
        return f"{name} wird {done}."

    async def report(self, pod: str, proposal: Proposal) -> None:
        """Tell the chosen phones that something was opened by voice; without one it appears in Home Assistant."""
        person, room = self.c.hass.states.get(proposal.person), self.c.surroundings(pod)[0]
        text = (f"{self.name(proposal.entity_id)}: um {dt_util.now():%H:%M} Uhr per Sprache geöffnet, AKUDIKO {plain(room or '–')}, "
                f"Code von {plain(person.name) if person else 'unbekannt'}.")
        told = False
        for target in self.options.get("notify", []):
            try:
                async with asyncio.timeout(TIMEOUT):
                    if self.c.hass.states.get(target):
                        await self.c.hass.services.async_call("notify", "send_message", {"entity_id": target, "message": text}, blocking=True)
                    else:
                        await self.c.hass.services.async_call("notify", target.removeprefix("notify."), {"message": text}, blocking=True)
                told = True
            except (HomeAssistantError, ValueError, TimeoutError) as err:
                _LOGGER.warning("The message about an opened lock could not be sent: %s", type(err).__name__)
        if not told:
            persistent_notification.async_create(self.c.hass, text, "AKUDIKO")


def secured(state) -> bool:
    return state.domain == "lock" or state.domain == "cover" and state.attributes.get("device_class") in SECURED_COVERS
