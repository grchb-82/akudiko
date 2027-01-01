"""What finally became of a spoken request that the language model works on.

The model sometimes picks a wrong tool first. A refused step is therefore no
refusal of the request yet; that is decided with the answer of the model.
"""
from dataclasses import dataclass
from difflib import SequenceMatcher
import re

from .const import CONFIRMED, DENIED, UNCLEAR
from .refusal import NO_DATA

MARKERS = (DENIED, CONFIRMED, UNCLEAR)
WRITTEN = re.compile(r"\bAKUDIKO_\w*")


def marker_of(speech: str | None) -> str | None:
    """Marker in an answer. The model sometimes misspells one, for example AKUDIKO_DENIKO; then the most similar one is meant."""
    written = WRITTEN.findall(speech or "")
    exact = next((marker for marker in MARKERS if marker in written), None)
    return exact or (max(MARKERS, key=lambda marker: SequenceMatcher(None, written[0], marker).ratio()) if written else None)


@dataclass
class Steps:
    failed: bool = False      # some step was not carried out
    refused: bool = False     # and that by the rules of AKUDIKO, not only by the model
    done: bool = False
    notice: str = ""          # reason of the last refusal


class Outcomes:
    def __init__(self):
        self.open: dict[str, Steps] = {}      # device -> steps of the request in progress

    def begin(self, pod: str | None) -> None:
        self.open[pod] = Steps()

    def refused(self, pod: str | None, notice: str = "", *, by_rule: bool = True) -> bool:
        """Note a refusal. False if nobody waits for the answer, e.g. with another agent."""
        if (steps := self.open.get(pod)) is None:
            return False
        steps.failed = True
        if by_rule:
            steps.refused, steps.notice = True, notice
        return True

    def done(self, pod: str | None) -> None:
        if (steps := self.open.get(pod)) is not None:
            steps.done = True

    def unknown(self, pod: str | None, speech: str | None) -> bool:
        """Whether the model has found nothing for a question, without a refusal by the rules."""
        steps = self.open.get(pod)
        return (steps is not None and not steps.refused and not steps.done
                and ((speech or "").strip() == NO_DATA or marker_of(speech) in (DENIED, CONFIRMED)))

    def end(self, pod: str | None, speech: str | None, question: bool = False) -> tuple[str | None, str]:
        """Answer for the device and the reason of a refusal.

        A refused request is never confirmed, a marker is never read aloud, and a
        question without data is no refusal. Without data and without a question
        the sentence was probably misheard.
        """
        steps = self.open.pop(pod, Steps())
        marker = marker_of(speech)
        # A tone is no answer to a question, unless something was carried out.
        if marker == CONFIRMED and (steps.failed or question) and not steps.done:
            marker = DENIED
        if not question and not steps.done and (speech or "").strip() == NO_DATA:
            marker = UNCLEAR
        if marker == UNCLEAR and steps.refused:
            marker = DENIED
        if marker == DENIED:
            return (NO_DATA, "") if question and not steps.refused else (DENIED, steps.notice)
        return marker or speech, ""
