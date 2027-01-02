"""Keeps values that only certain persons may hear out of the talks of all others.

Which person is speaking is derived from the beacon closest to the asked device
and from the spoken code of this person.
A language model remembers a talk for some minutes. If somebody else goes on with
it, the model gets a new talk that does not contain the restricted values.
"""
from dataclasses import dataclass

from .crew import CAPTAIN, FIRST_OFFICER
from .refusal import REQUIRED, Refusal

ENDED = "ended"    # belongs to nobody any more
KEEP = 3600.0    # seconds; longer than Home Assistant keeps an unused talk
NOT_CONFIGURED = Refusal("Dafür muss erst der Captain in den AKUDIKO-Optionen festgelegt werden.", "NICHT EINGERICHTET")
NO_BEACON = "Das sage ich nur {}. Hier empfange ich gerade keinen Beacon."
NOT_ALLOWED = "Das sage ich nur {}."
NAMES = {(CAPTAIN,): "dem Captain", (CAPTAIN, FIRST_OFFICER): "dem Captain oder Nummer 1"}
# Entities of these integrations are restricted even if they are released one by one.
RESTRICTED = {"dodena_soma": (CAPTAIN,), "dodena_zyxel": (CAPTAIN, FIRST_OFFICER)}


@dataclass
class Talk:
    person: str | None        # authorized person whose values the talk contains
    model_id: str | None      # talk with the language model
    at: float


class PrivateTalk:
    def __init__(self, management):
        self.crew = management.crew
        self.codes = management.codes
        self.clock = management.anchors.clock
        self.used: set[str] = set()                   # devices whose current answer contains personal values
        self.talks: dict[str, Talk] = {}

    def closed(self, pod: str, ranks: tuple[str, ...]) -> str | None:
        """The same as refusal() in few words for the display; it does not count as an answer."""
        if not self.crew.present(pod, ranks):
            return "Kein Beacon" if self.crew.closest(pod) is None else "Nicht berechtigt"
        if (problem := self.codes.gate(pod)) is None:
            return None
        return "Code sagen" if problem == REQUIRED else "Kein Code"

    def refusal(self, pod: str, ranks: tuple[str, ...]) -> str | None:
        """Reason why the person at the device may not hear a value, or None if it is allowed."""
        if self.crew.present(pod, ranks):
            if problem := self.codes.gate(pod):
                return problem
            self.used.add(pod)
            return None
        if not self.crew.members(ranks):
            return NOT_CONFIGURED
        sentence, notice = (NOT_ALLOWED, "NICHT BERECHTIGT") if self.crew.closest(pod) else (NO_BEACON, "KEIN BEACON")
        return Refusal(sentence.format(NAMES[ranks]), notice)

    def begin(self, pod: str) -> None:
        self.used.discard(pod)

    def end(self, pod: str) -> bool:
        """Whether the answer contains personal values."""
        private = pod in self.used
        self.used.discard(pod)
        return private

    def model_talk(self, pod: str, conversation_id: str | None) -> str | None:
        """Talk for the language model; None starts a new one."""
        now = self.clock()
        self.talks = {key: talk for key, talk in self.talks.items() if now - talk.at < KEEP}
        if conversation_id is None or (talk := self.talks.get(conversation_id)) is None:
            return conversation_id
        if talk.person and self.codes.granted(pod) != talk.person:
            talk.model_id, talk.person = None, None
        return talk.model_id

    def remember(self, pod: str, conversation_id: str | None, model_id: str | None, private: bool) -> bool:
        """Note after an answer of the model whether the talk contains personal values, and return it."""
        for key in {conversation_id, model_id} - {None}:
            talk = self.talks.get(key)
            if talk is None and not private:
                continue
            person = self.codes.granted(pod) if private else talk.person
            # An authorization that has just ended must not open the talk for the next person.
            self.talks[key] = Talk(person or (ENDED if private else None), model_id, self.clock())
            private = private or bool(person)
        return private
