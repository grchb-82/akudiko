"""Keeps values that only certain persons may hear out of the talks of all others.

Which person is speaking is derived from the beacon closest to the asked device.
A language model remembers a talk for some minutes. If somebody else goes on with
it, the model gets a new talk that does not contain the restricted values.
"""
from dataclasses import dataclass

from .crew import CAPTAIN, FIRST_OFFICER

KEEP = 3600.0    # seconds; longer than Home Assistant keeps an unused talk
NOT_CONFIGURED = "Dafür muss erst der Captain in den AKUDIKO-Optionen festgelegt werden."
NO_BEACON = "Das sage ich nur {}. Hier empfange ich gerade keinen Beacon."
NOT_ALLOWED = "Das sage ich nur {}."
NAMES = {(CAPTAIN,): "dem Captain", (CAPTAIN, FIRST_OFFICER): "dem Captain oder Nummer 1"}
# Entities of these integrations are restricted even if they are released one by one.
RESTRICTED = {"dodena_soma": (CAPTAIN,), "dodena_zyxel": (CAPTAIN, FIRST_OFFICER)}


@dataclass
class Talk:
    ranks: tuple[str, ...]
    model_id: str | None      # talk with the language model
    at: float


class PrivateTalk:
    def __init__(self, management):
        self.crew = management.crew
        self.clock = management.anchors.clock
        self.used: dict[str, tuple[str, ...]] = {}    # device -> ranks needed for the current answer
        self.talks: dict[str, Talk] = {}

    def refusal(self, pod: str, ranks: tuple[str, ...]) -> str | None:
        """Reason why the person at the device may not hear a value, or None if it is allowed."""
        if self.crew.present(pod, ranks):
            # The captain alone is stricter than captain or first officer.
            self.used[pod] = min(self.used.get(pod, ranks), ranks, key=len)
            return None
        if not self.crew.members(ranks):
            return NOT_CONFIGURED
        return (NOT_ALLOWED if self.crew.closest(pod) else NO_BEACON).format(NAMES[ranks])

    def begin(self, pod: str) -> None:
        self.used.pop(pod, None)

    def end(self, pod: str) -> tuple[str, ...]:
        """Ranks that were needed for the answer; empty if everybody may hear it."""
        return self.used.pop(pod, ())

    def model_talk(self, pod: str, conversation_id: str | None) -> str | None:
        """Talk for the language model; None starts a new one."""
        now = self.clock()
        self.talks = {key: talk for key, talk in self.talks.items() if now - talk.at < KEEP}
        if conversation_id is None or (talk := self.talks.get(conversation_id)) is None:
            return conversation_id
        if talk.ranks and not self.crew.present(pod, talk.ranks):
            talk.model_id, talk.ranks = None, ()
        return talk.model_id

    def remember(self, conversation_id: str | None, model_id: str | None, ranks: tuple[str, ...]) -> bool:
        """Note after an answer of the model whether the talk contains restricted values, and return it."""
        private = bool(ranks)
        for key in {conversation_id, model_id} - {None}:
            talk = self.talks.get(key)
            if talk is None and not ranks:
                continue
            needed = min((r for r in (ranks, talk.ranks if talk else ()) if r), key=len, default=())
            self.talks[key] = Talk(needed, model_id, self.clock())
            private = private or bool(needed)
        return private
