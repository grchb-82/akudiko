"""When a ringing counts: how many devices have to hear it, the quiet time, and who has heard the last ones.

One device alone may take another sound for the doorbell. Several devices, or somebody who rings
a second time, make it more certain. A device tells itself whether there is any doubt.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time as clock_time
import time

from homeassistant.util import dt as dt_util

AUTOMATIC = "auto"
LEAST = ("1", AUTOMATIC, "2", "3", "4")       # devices that have to hear a ringing
TOGETHER, LATE = 2.0, 4.0               # seconds in which several devices hear the same ringing; the late ones only join
AGAIN = 60.0                            # seconds in which a second ringing confirms the first one
SAME = 8.0                              # seconds in which a device hears the same ringing only once
MOST_SHOWN = 5                          # last ringings that are kept for the options
QUIETER = 40                            # percent of the usual volume in the quiet time


@dataclass
class Ringing:
    at: float
    when: datetime
    heard: dict[str, bool] = field(default_factory=dict)       # device -> whether it had no doubt
    told: bool = False
    wrong: bool = False


class Judge:
    def __init__(self):
        self.clock = time.monotonic
        self.last: list[Ringing] = []         # the newest one first

    def heard(self, pod: str, certain: bool, least: str, able: int) -> bool:
        """Note that a device has heard the doorbell. True if this is enough to tell it.

        "able" is the number of devices that can hear it at the moment; more are never needed.
        """
        now = self.clock()
        if not self.last or now - self.last[0].at > TOGETHER:
            self.last = [Ringing(now, dt_util.now()), *self.last][:MOST_SHOWN]
        ringing = self.last[0]
        ringing.heard[pod] = certain or ringing.heard.get(pod, False)
        before = self.last[1] if len(self.last) > 1 else None
        needed = 2 if least == AUTOMATIC else int(least)
        enough = (len(ringing.heard) >= max(1, min(needed, able))
                  or least == AUTOMATIC and any(ringing.heard.values())
                  or before is not None and not before.wrong and SAME <= ringing.at - before.at <= AGAIN)
        ringing.told = ringing.told or enough
        return enough

    def joined(self, pod: str, certain: bool) -> None:
        """Note a device that has heard a ringing which was told already."""
        if self.last and self.clock() - self.last[0].at <= LATE:
            self.last[0].heard[pod] = certain or self.last[0].heard.get(pod, False)

    def lately(self, seconds: float) -> Ringing | None:
        """The last ringing that was told, unless it is too long ago or already known as a mistake."""
        found = next((ringing for ringing in self.last if ringing.told), None)
        return found if found and not found.wrong and self.clock() - found.at <= seconds else None


def quiet(config: dict, now: datetime) -> bool:
    """Whether it is the quiet time, which may go on after midnight."""
    if not config["quiet"]:
        return False
    begin, end = (clock_time.fromisoformat(config[key]) for key in ("quiet_from", "quiet_to"))
    at = now.time()
    return begin <= at < end if begin <= end else at >= begin or at < end
