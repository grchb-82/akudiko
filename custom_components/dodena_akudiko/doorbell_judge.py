"""When a ringing counts: how many devices have to hear it, the quiet time, what every device then does, and
who has heard the last ones.

One device alone may take another sound for the doorbell. Several devices, or somebody who rings
a second time, make it more certain. A device tells itself whether there is any doubt; a second ringing
only confirms the first one if there was none about both of them.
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
QUIETER = 40                            # percent of the usual volume of a quiet sound
# What a device does when somebody rings; none of them means that it does nothing.
SHOWN, QUIET, LOUD = REPORTS = ("picture", "quiet", "loud")
BY_DAY, AT_NIGHT = [SHOWN, LOUD], []     # until something is chosen, also for devices that come later


@dataclass
class Ringing:
    at: float
    when: datetime
    heard: dict[str, bool] = field(default_factory=dict)       # device -> whether it had no doubt
    needed: int = 1                                            # devices that had to hear it
    again: bool = False                                        # confirmed by ringing a second time
    told: bool = False
    wrong: bool = False

    @property
    def certain(self) -> bool:
        return any(self.heard.values())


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
        ringing.needed = max(1, min(2 if least == AUTOMATIC else int(least), able))
        ringing.again = (before is not None and not before.wrong and before.certain and ringing.certain
                         and SAME <= ringing.at - before.at <= AGAIN)
        enough = (len(ringing.heard) >= ringing.needed or least == AUTOMATIC and ringing.certain or ringing.again)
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


def reports(stored: dict, pods: list[str], at_night: bool) -> dict[str, list[str]]:
    """What every device does when somebody rings, by day or in the quiet time.

    The options before 0.7.12 had a list of devices for every kind of report.
    """
    key = "night_reports" if at_night else "reports"
    if key in stored:
        return {pod: stored[key].get(pod, AT_NIGHT if at_night else BY_DAY) for pod in pods}
    chosen = stored.get("reporters")
    if not at_night:
        return {pod: BY_DAY if chosen is None or pod in chosen else [] for pod in pods}
    allowed = [pod for pod in pods if chosen is None or pod in chosen]
    return {pod: [] if pod not in allowed else [SHOWN] if pod in stored.get("quiet_picture", ())
            else [SHOWN, QUIET] if pod in stored.get("quiet_sound", ()) else AT_NIGHT for pod in pods}


def share(report: list[str]) -> int | None:
    """Volume in percent of the usual one, or None without a sound."""
    return 100 if LOUD in report else QUIETER if QUIET in report else None


def quiet(config: dict, now: datetime) -> bool:
    """Whether it is the quiet time, which may go on after midnight."""
    if not config["quiet"]:
        return False
    begin, end = (clock_time.fromisoformat(config[key]) for key in ("quiet_from", "quiet_to"))
    at = now.time()
    return begin <= at < end if begin <= end else at >= begin or at < end
