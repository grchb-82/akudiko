"""Questions about a helper that is called by its name or an alias, for example "Wer hat Mülldienst?".

Such a name often resembles another topic: "Müll" sounds like the calendar, "Spülmaschine" like a
device. The language model then looks in the wrong place, so AKUDIKO answers these questions itself.
Only helpers whose value is a word are meant, for example a dropdown with the names of the family.
"""
from __future__ import annotations

import re

from homeassistant.core import State
from homeassistant.helpers import entity_registry as er

from .dodena.values import MISSING, listing, number, plain
from .scope import akin
from .sentences import LONGEST, is_question, words

# Dropdowns, and what somebody has made of them with a template; other sensors have states in English.
PLATFORMS = {"input_select": frozenset({"input_select"}), "template": frozenset({"select", "sensor"})}
# Words that say that somebody is in charge, on their own or at the end of a longer word
IN_CHARGE = r"(?:zuständigkeit(?:en)?|verantwortung|verantwortlichkeit|dienst|aufgabe)"
JOINED = re.compile(rf"(?P<topic>\w{{3,}}?){IN_CHARGE}")
DUTY = re.compile(rf"{IN_CHARGE}|zuständig|verantwortlich|dran|reihe|verpflichtet")
# What else may be in a question about the present value ...
FILL = frozenset("wer wem wen was wie welche welcher welches welchen ist sind hat haben lautet steht der die das den dem des ein eine einen "
                 "und denn eigentlich gerade aktuell heute momentan im in am an auf bei beim für mit von vom zu zum zur es mir uns sage sag "
                 "nenne wert zustand status eingestellt eingetragen ausgewählt gesetzt gewählt".split())
# ... and in one about the person who is in charge.
TASK = frozenset("muss soll darf macht machen kümmert sich um bringt bringen leert leeren räumt räumen holt holen raus rein runter hoch weg aus "
                 "ein ab übernimmt gehört".split())


# "Welchen Dienst hat Anna?", "Wofür ist Anna heute zuständig?"
DUTY_OF = tuple(re.compile(pattern) for pattern in (
    r"(?:welche[nrs]?|was für (?:einen |ein )?|hat) (?:dienste?|aufgaben?dienste?|zuständigkeit(?:en)?) (?:hat|haben|habe) (?P<person>\w+)(?: (?:heute|gerade|denn|eigentlich))*",
    r"(?:wofür|für was) (?:ist|bin) (?P<person>\w+)(?: (?:heute|gerade|denn|eigentlich))* (?:zuständig|verantwortlich|eingeteilt)",
    r"(?:hat|habe) (?P<person>\w+)(?: (?:heute|gerade|denn))*(?: (?:einen|irgendeinen))? dienst"))


def duty_of(text: str) -> str | None:
    """Person whose duties somebody asks for."""
    sentence = words(text) if len(text) <= LONGEST else ""
    return next((match["person"] for pattern in DUTY_OF if (match := pattern.fullmatch(sentence))), None)


def topic(name: str) -> tuple[str, ...]:
    """Words that say what a duty is about: "Müllzuständigkeit" and "Dienst Müll" become "müll"."""
    found = [JOINED.sub(r"\g<topic>", word) if JOINED.fullmatch(word) else word for word in split(name)]
    return tuple(word for word in found if not DUTY.fullmatch(word) and word not in FILL)


def split(text: str) -> list[str]:
    return words(text).replace("-", " ").split()


def left_over(sentence: list[str], title) -> list[str] | None:
    """Rest of a sentence without the words of a title, or None if one of them was not said."""
    if not title or not all(any(akin(word, part) for word in sentence) for part in title):
        return None
    return [word for word in sentence if not any(akin(word, part) for part in title)]


class NamedHelpers:
    def __init__(self, management):
        self.m = management
        self.c = management.c

    def titles(self) -> dict[str, list[str]]:
        """Helpers with a word as value -> name and aliases."""
        found = {}
        for entity in er.async_get(self.c.hass).entities.values():
            if entity.domain in PLATFORMS.get(entity.platform, ()) and not entity.device_id and not entity.disabled_by:
                state = self.c.hass.states.get(entity.entity_id)
                if state and self.is_word(state):
                    found[entity.entity_id] = self.m.scope.titles(entity)
        return found

    @staticmethod
    def is_word(state: State) -> bool:
        return not (state.attributes.get("unit_of_measurement") or state.attributes.get("state_class")
                    or state.attributes.get("device_class") in ("timestamp", "date") or number(state.state) is not None)

    def meant(self, text: str) -> list[str]:
        """Helpers that a question is about; the best match wins."""
        sentence, best = split(text), {}
        who = sentence[:1] == ["wer"]
        duty = any(DUTY.fullmatch(word) or JOINED.fullmatch(word) for word in sentence)
        # Without such a word "Wer hat ..." and "Wer ist ..." ask for something that a helper does not know.
        about_duty = who and (duty or not {"hat", "ist"} & set(sentence))
        for entity_id, titles in self.titles().items():
            for title in titles:
                rest = left_over(sentence, tuple(split(title)))
                if rest is not None and all(word in FILL or DUTY.fullmatch(word) for word in rest):
                    best[entity_id] = max(best.get(entity_id, 0), 2 * len(split(title)) + 1)
                elif about_duty and (subject := topic(title)):
                    rest = left_over(list(topic(text)), subject)
                    if rest is not None and all(word in FILL or word in TASK for word in rest):
                        best[entity_id] = max(best.get(entity_id, 0), 2 * len(subject))
        return [entity_id for entity_id, score in best.items() if score == max(best.values())]

    def duties(self, pod: str, name: str) -> str | None:
        """Everything a person is in charge of; None if there is no list of duties."""
        if name in ("ich", "wir"):
            label = self.m.crew.closest(pod)
            name = (self.m.presence.person_name(label) or label).split()[0] if label else name
        known = {entity_id: titles for entity_id, titles in self.titles().items()
                 if any(DUTY.fullmatch(word) or JOINED.fullmatch(word) for title in titles for word in split(title))
                 and self.m.personal_reminders.conditions.readable_at(pod, entity_id)}
        if not known:
            return None
        shown = plain(name).title()
        found = [plain(titles[0]) for entity_id, titles in known.items()
                 if split(self.c.hass.states.get(entity_id).state)[:1] == [name.casefold()]]
        return f"{shown}: {listing(sorted(found))}." if found else f"Für {shown} ist gerade kein Dienst eingetragen."

    def answer(self, pod: str, text: str) -> str | None:
        """Present value, or None if the sentence is about something else."""
        if not is_question(text):
            return None
        self.c.verify_origin(pod)
        if name := duty_of(text):
            return self.duties(pod, name)
        # What is not released is left to the language model, which does not get to know it either.
        found = [self.c.hass.states.get(entity_id) for entity_id in self.meant(text)
                 if self.m.personal_reminders.conditions.readable_at(pod, entity_id)]
        if not found:
            return None
        if len(found) == 1 and split(text)[0] == "wer" and found[0].state not in MISSING:
            return f"{plain(found[0].state)}."
        return " ".join(f"{plain(state.name)}: {'Das ist gerade nicht bekannt' if state.state in MISSING else plain(state.state)}."
                        for state in found)
