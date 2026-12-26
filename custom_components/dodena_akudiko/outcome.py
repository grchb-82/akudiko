"""What finally became of a spoken request that the language model works on.

The model sometimes picks a wrong tool first. A refused step is therefore no
refusal of the request yet; that is decided with the answer of the model.
"""
from dataclasses import dataclass

from .const import CONFIRMED, DENIED


@dataclass
class Steps:
    refused: bool = False
    done: bool = False


class Outcomes:
    def __init__(self):
        self.open: dict[str, Steps] = {}      # device -> steps of the request in progress

    def begin(self, pod: str | None) -> None:
        self.open[pod] = Steps()

    def refused(self, pod: str | None) -> bool:
        """Note a refusal. False if nobody waits for the answer, e.g. with another agent."""
        if (steps := self.open.get(pod)) is None:
            return False
        steps.refused = True
        return True

    def done(self, pod: str | None) -> None:
        if (steps := self.open.get(pod)) is not None:
            steps.done = True

    def end(self, pod: str | None, speech: str | None) -> str | None:
        """Answer for the device: a refused request is never confirmed, and a marker is never read aloud."""
        steps = self.open.pop(pod, Steps())
        marker = next((marker for marker in (DENIED, CONFIRMED) if marker in (speech or "")), None)
        if marker == CONFIRMED and steps.refused and not steps.done:
            return DENIED
        return marker or speech
