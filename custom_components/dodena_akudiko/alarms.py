"""Alarm clocks of a pod, set by voice. The schedules themselves run on the pod."""
from homeassistant.util import dt as dt_util

from .const import RINGING_ACTION
from .policy import Denied

STATUS_NAME = "AKUDIKO Wecker Status"
# Switch, minute of the day and weekdays of every alarm, by their names on the pod.
ALARMS = {
    1: ("AKUDIKO Pod Wecker", "AKUDIKO Weckminute des Tages", "AKUDIKO Wecker 1 Wochentage"),
    2: ("AKUDIKO Wecker 2 aktiv", "AKUDIKO Wecker 2 Weckminute", "AKUDIKO Wecker 2 Wochentage"),
    3: ("AKUDIKO Wecker 3 aktiv", "AKUDIKO Wecker 3 Weckminute", "AKUDIKO Wecker 3 Wochentage"),
}
WEEKDAYS = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")


def clock(minute: int) -> str:
    return f"{minute // 60}:{minute % 60:02d} Uhr"


def next_ring(minute: int, days: int, weekday: int, now: int) -> tuple[int, int]:
    """Minutes until an alarm rings and its weekday; days 0 = once, otherwise Monday = 1."""
    for offset in range(8):
        day, wait = (weekday + offset) % 7, offset * 1440 + minute - now
        if wait > 0 and (not days or days & 1 << day):
            return wait, day
    return 7 * 1440, weekday


class Alarms:
    def __init__(self, management):
        self.m = management

    def number(self, pod, name) -> int:
        try:
            return int(float(self.m.state(pod, "number", name)))
        except ValueError as err:
            raise Denied("alarm unavailable") from err

    def ringing(self, pod) -> bool:
        """An alarm clock is ringing at this device, also while it pauses for a request."""
        return self.m.state(pod, "sensor", STATUS_NAME) in ("Ringing", "Remote")

    async def answer(self, pod, snooze: bool) -> None:
        """Stop the ringing or let it start again after five minutes; the setting of the alarm stays."""
        self.m.c.verify_origin(pod)
        await self.m.run_pod_action(pod, RINGING_ACTION, snooze=snooze)

    def active(self, pod) -> list[int]:
        return [slot for slot, (switch, _, _) in ALARMS.items() if self.m.state(pod, "switch", switch) == "on"]

    def status(self, pod) -> list[dict]:
        self.m.c.verify_origin(pod)
        active = self.active(pod)
        return [{"number": slot, "active": slot in active, "time": clock(self.number(pod, minute))}
                for slot, (_, minute, _) in ALARMS.items()]

    async def set(self, pod, slot: int | None, minute: int) -> str | None:
        """Set the time and switch the alarm on; a text is returned if there is something to say."""
        self.m.c.verify_origin(pod)
        chosen = slot
        if chosen is None:
            chosen = next((number for number in ALARMS if number not in self.active(pod)), None)
            if chosen is None:
                return "Alle drei Wecker sind aktiv. Bitte Wecker 1, 2 oder 3 nennen."
        if chosen not in ALARMS or not 0 <= minute < 1440:
            raise Denied("invalid alarm")
        switch, time, weekdays = ALARMS[chosen]
        days, now = self.number(pod, weekdays), dt_util.now()
        await self.m.set_pod_entity(pod, "number", time, "set_value", value=minute)
        await self.m.set_pod_entity(pod, "switch", switch, "turn_on")
        wait, day = next_ring(minute, days, now.weekday(), now.hour * 60 + now.minute)
        if wait > 1440:
            return f"Wecker {chosen} klingelt erst am {WEEKDAYS[day]} um {clock(minute)}."
        return None if slot else f"Wecker {chosen} ist auf {clock(minute)} gestellt."

    async def switch(self, pod, slot: int | None, on: bool) -> str | None:
        self.m.c.verify_origin(pod)
        active = self.active(pod)
        if slot is None:
            if on or len(active) > 1:
                return "Bitte Wecker 1, 2 oder 3 nennen."
            if not active:
                return "Es ist kein Wecker aktiv."
            slot = active[0]
        if slot not in ALARMS:
            raise Denied("invalid alarm")
        await self.m.set_pod_entity(pod, "switch", ALARMS[slot][0], "turn_on" if on else "turn_off")
        return None
