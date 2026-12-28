"""What "on" and "off" of a helper mean, for example whether somebody has taken a tablet.

The administrator describes both states in the options. A question about such a helper is answered
without the language model, together with the time of the last change. If one of the states means that
something is done, it can also be entered by voice, but only after a clear yes.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import re
import time

from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import CONFIRMED, MEANINGS_OPTION
from .dodena.values import MISSING, listing, moment, plain
from .scope import akin
from .sentences import is_question, words

CONFIRM_WITHIN = 60.0
LOOK_BACK = timedelta(days=30)       # in the history, for the time of the last change
DOMAINS = ("input_boolean", "switch", "binary_sensor")
CHANGEABLE = ("input_boolean", "switch")
# "Wann muss ..." asks for something else than the present state.
OTHER_MATTER = re.compile(r"\b(?:warum|wieso|weshalb|wie oft|wie ?viele?|wann (?:muss|müssen|soll|sollen|darf|kommt|gibt)|gestern|"
                          r"vorgestern|letzte\w*|bescheid|erinner\w*|termin|kalender|liste|einkauf\w*)\b")
COMMAND = re.compile(r"(?:schalt|mach|stell|setz|dreh|aktivier|deaktivier|zeig|öffne|schliess|kauf|bestell)")


class Meanings:
    """Also a question for a confirmation, see Conversation.confirmations."""
    declined = "In Ordnung, nichts eingetragen."

    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.clock = time.monotonic
        self.question = ""
        self.open: dict[str, tuple[str, str, float]] = {}                     # device -> entity, question and end
        self.choice: dict[str, tuple[list[str], float]] = {}                  # device -> helpers of "Which one?" and end
        self.changes: dict[str, tuple[str, datetime, datetime | None]] = {}   # entity -> state, last_changed, real change

    @property
    def options(self) -> dict[str, dict]:
        return self.c.options.get(MEANINGS_OPTION, {})

    def of(self, entity_id: str) -> str | None:
        """Meaning of the present state."""
        state = self.c.hass.states.get(entity_id)
        return self.options.get(entity_id, {}).get(state.state) or None if state else None

    # Which helper is meant

    def spoken_of(self, pod: str, sentence: str) -> list[str]:
        """Helpers that everybody may hear here and whose whole name or alias was said, or a word that several of them share."""
        said, known = set(sentence.replace("-", " ").split()), {}
        for entity_id in self.options:
            if self.c.hass.states.get(entity_id) and self.m.personal_reminders.conditions.readable_at(pod, entity_id):
                known[entity_id] = [self.own_words(title) for title in self.titles(entity_id)]

        def heard(word: str) -> bool:
            return any(akin(spoken, word) for spoken in said)
        whole = [entity_id for entity_id, titles in known.items() if any(title and all(map(heard, title)) for title in titles)]
        if whole:
            return whole

        def shared(word: str) -> bool:
            return sum(any(akin(word, other) for title in titles for other in title) for titles in known.values()) > 1
        # "Anna" alone says nothing about the tablet.
        return [entity_id for entity_id, titles in known.items() if any(heard(word) and shared(word) for title in titles for word in title)]

    def titles(self, entity_id: str) -> list[str]:
        entity = er.async_get(self.c.hass).async_get(entity_id)
        return self.m.scope.titles(entity) if entity else [self.c.hass.states.get(entity_id).name]

    @staticmethod
    def own_words(title: str) -> list[str]:
        return [word for word in words(title).replace("-", " ").split() if len(word) > 2]

    async def answer(self, pod: str, text: str) -> str | None:
        """Answer to a question or a report about a helper, or None if the sentence is about something else."""
        sentence = words(text)
        if not self.options or OTHER_MATTER.search(sentence) or COMMAND.match(sentence):
            return None
        self.c.verify_origin(pod)
        offered, until = self.choice.pop(pod, ([], 0.0))
        if self.clock() < until and (chosen := self.chosen(offered, sentence)):
            return await self.propose(pod, chosen)
        found = self.spoken_of(pod, sentence)
        if not found:
            return None
        if is_question(text):
            return " ".join([await self.sentence(entity_id) for entity_id in found])
        return await self.report(pod, found, sentence)

    async def sentence(self, entity_id: str) -> str:
        """For example "Tablette Anna: genommen, seit heute um 08:12 Uhr."."""
        state = self.c.hass.states.get(entity_id)
        meaning = self.of(entity_id)
        if meaning is None:
            return f"{plain(state.name)}: Das ist gerade nicht bekannt."
        since = await self.since(state)
        return f"{plain(state.name)}: {plain(meaning)}{f', seit {moment(since)}' if since else ''}."

    async def since(self, state) -> datetime | None:
        """Time of the real change; a restart of Home Assistant is none."""
        known = self.changes.get(state.entity_id)
        if known and known[:2] == (state.state, state.last_changed):
            return known[2]
        history, since = self.m.history, None
        if history.available():
            now = dt_util.utcnow()
            rows = [row for row in await history.states(state.entity_id, now - LOOK_BACK, now) if row.state not in MISSING]
            before = next((i for i in range(len(rows) - 1, -1, -1) if rows[i].state != state.state), None)
            if before is not None:
                # The recorder writes a few seconds later: a change that is still missing there has just happened.
                since = rows[before + 1].last_changed if before + 1 < len(rows) else state.last_changed
        self.changes[state.entity_id] = state.state, state.last_changed, since
        return since

    # Entering that something is done

    async def report(self, pod: str, found: list[str], sentence: str) -> str | None:
        """ "Anna hat die Tablette genommen": asks before it is entered."""
        found = [entity_id for entity_id in found if self.options[entity_id].get("done") in ("on", "off")]
        if not found or not self.finished(found, sentence):
            return None
        if len(found) > 1:
            self.choice[pod] = found, self.clock() + CONFIRM_WITHIN
            return f"Was ist gemeint: {listing([plain(self.c.hass.states.get(entity_id).name) for entity_id in found], 'oder')}?"
        return await self.propose(pod, found[0])

    def chosen(self, offered: list[str], sentence: str) -> str | None:
        """The one helper whose own word is in the answer, for example "die von Anna"."""
        said = set(sentence.replace("-", " ").split())
        names = {entity_id: self.own_words(state.name) for entity_id in offered if (state := self.c.hass.states.get(entity_id))}

        def common(word: str) -> bool:
            return all(any(akin(word, other) for other in name) for name in names.values())
        found = [entity_id for entity_id, name in names.items()
                 if any(akin(spoken, word) for spoken in said for word in name if not common(word))]
        return found[0] if len(found) == 1 else None

    def is_done(self, entity_id: str, operation: str) -> bool:
        """Whether a command would enter that something is done, which needs a yes."""
        done = self.options.get(entity_id, {}).get("done")
        return done in ("on", "off") and operation == f"turn_{done}"

    async def propose(self, pod: str, entity_id: str) -> str:
        """The question before something is entered as done, or that it is entered already."""
        name = plain(self.c.hass.states.get(entity_id).name)
        if self.c.hass.states.get(entity_id).state == self.options[entity_id]["done"]:
            return f"Das ist schon eingetragen. {await self.sentence(entity_id)}"
        self.c.require(pod, entity_id, write=True)
        self.question = f"{name}: {plain(self.options[entity_id][self.options[entity_id]['done']])}. Soll ich das eintragen?"
        self.open[pod] = entity_id, self.question, self.clock() + CONFIRM_WITHIN
        return self.question

    def finished(self, found: list[str], sentence: str) -> bool:
        """Whether a sentence says that it is done: with a word of the description, or in general."""
        described = {word for entity_id in found for word in words(self.options[entity_id][self.options[entity_id]["done"]]).split()
                     if len(word) > 4}
        said = set(sentence.split())
        return "nicht" not in said and bool(said & (described | {"erledigt", "genommen", "fertig", "abhaken", "abgehakt", "gemacht"}))

    def pending(self, pod: str | None) -> bool:
        entry = self.open.get(pod)
        if entry is None or entry[2] <= self.clock():
            return False
        self.question = entry[1]
        return True

    def asked(self, pod: str) -> str | None:
        """Question that the language model has caused and has to pass on."""
        return self.question if self.pending(pod) else None

    def discard(self, pod: str) -> None:
        self.open.pop(pod, None)

    async def confirm(self, pod: str) -> str:
        """Checks the permission again and enters it."""
        entity_id, _, _ = self.open.pop(pod)
        await self.c.command(pod, entity_id, f"turn_{self.options[entity_id]['done']}")
        return CONFIRMED
