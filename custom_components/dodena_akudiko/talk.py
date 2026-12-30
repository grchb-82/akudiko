"""Conversations without a wake word: after a spoken answer the device listens again for a moment.

The device closes the microphone by itself if nobody speaks, see follow_up.h of the firmware. Here it is
decided after which answers it opens at all. A television in the background must not keep it open.
"""
from __future__ import annotations

import re
import time

from .const import CONFIRMED, CONVERSATION_NAME, DENIED, UNCLEAR
from .refusal import NO_DATA, NOT_UNDERSTOOD
from .sentences import words

LONGEST_PAUSE = 120.0      # seconds between two answers of one conversation
MOST_ANSWERS = 20          # then the wake word is needed again
FINISHED = frozenset({"", CONFIRMED, DENIED, UNCLEAR, NO_DATA, NOT_UNDERSTOOD, "Erledigt.", "Abgelehnt."})
END = re.compile(r"(?:(?:nein|ok|okay|gut|super|alles klar)[, ]+)?(?:vielen dank|danke(?: schön| dir| sehr)?|stopp?|ende|schluss|fertig|tschüss|"
                 r"das (?:wars|war es|war s|ist alles)(?: schon)?|nichts(?: mehr| weiter)?|nein|passt(?: so)?|alles klar|okay|ok)"
                 r"(?: (?:akudiko|computer))?")


class Talk:
    def __init__(self, management):
        self.m = management
        self.clock = time.monotonic
        self.answers: dict[str, tuple[float, int]] = {}      # device -> time and number of the last answer

    def clear(self) -> None:
        self.answers.clear()

    def running(self, pod: str) -> bool:
        last = self.answers.get(pod)
        return last is not None and self.clock() - last[0] <= LONGEST_PAUSE

    def goes_on(self, pod: str, answer: str | None) -> bool:
        """Whether the device shall listen again after this answer."""
        number = self.answers[pod][1] + 1 if self.running(pod) else 1
        self.answers.pop(pod, None)
        if (answer or "").strip() in FINISHED or number > MOST_ANSWERS or not self.allowed(pod):
            return False
        self.answers[pod] = self.clock(), number
        return True

    def allowed(self, pod: str) -> bool:
        """Older firmware has no such switch and could not close the microphone in time."""
        return (self.m.state(pod, "switch", CONVERSATION_NAME) == "on" and self.m.state(pod, "switch", "Private Mode") != "on"
                and self.m.state(pod, "select", "AKUDIKO Alarmstufe") in ("", "Normal") and not self.m.alarms.ringing(pod))

    def ended(self, pod: str, text: str) -> bool:
        """"Danke" or "Stopp" after an answer."""
        if not self.running(pod) or not END.fullmatch(words(text)):
            return False
        del self.answers[pod]
        return True
