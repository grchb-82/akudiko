"""Question before the red alert if the command was probably misheard."""
import time

from .const import CONFIRMED

QUESTION = "Roten Alarm auslösen?"
CONFIRM_WITHIN = 60.0


class AlertQuestion:
    """Asked only for persons who may start the alert; without a clear yes nothing happens."""
    question = QUESTION
    declined = "Kein Alarm."

    def __init__(self, management):
        self.m = management
        self.clock = time.monotonic
        self.open: dict[str, float] = {}        # device -> end of the question

    def ask(self, pod: str) -> str | None:
        """The question, or None for everybody else."""
        crew = self.m.crew
        if self.m.alert_active() or crew.closest(pod) not in crew.members():
            return None
        self.open[pod] = self.clock() + CONFIRM_WITHIN
        return QUESTION

    def pending(self, pod: str | None) -> bool:
        return self.open.get(pod, 0) > self.clock()

    def discard(self, pod: str) -> None:
        self.open.pop(pod, None)

    async def confirm(self, pod: str) -> str:
        """Checks the permission again, because somebody else may be closer now."""
        self.discard(pod)
        return await self.m.crew.red_alert(pod, True) or CONFIRMED
