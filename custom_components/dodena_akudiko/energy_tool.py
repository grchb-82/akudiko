"""Tool of the language model for the energy dashboard."""
from datetime import timedelta

import probatio as vol
from homeassistant.helpers import llm
from homeassistant.util import dt as dt_util

from .energy_sentences import AMOUNT, KINDS, TOPICS, Question, Span, day
from .knowledge_tools import PeriodTool
from .periods import InvalidPeriod, named_day

PROMPT_ENERGY = (
    " For the consumption or the costs of electricity, gas and water, for solar energy, the battery of the house and the feed-in "
    "call akudiko_energy without akudiko_list. It calculates everything itself; never calculate or estimate such figures. "
    "It knows nothing about the charge or the charging time of a car, a wallbox, a phone or another device; these are entities of "
    "akudiko_list."
)
DAY = "YYYY-MM-DD"


class EnergyTool(PeriodTool):
    name = "akudiko_energy"
    description = (
        "Energy dashboard of the house. value: amount for consumption or yield, cost for the costs, top for the largest consumers, now "
        "for the present power or the charge of the battery. topic battery is only the storage battery of the house, never that of a car. "
        "topic electricity is the whole consumption, grid only what was bought. "
        "Set device only if the user named a single device. To compare two periods give compare_first_day and compare_last_day."
    )
    parameters = vol.Schema({
        vol.Required("topic"): vol.In(list(TOPICS)),
        vol.Optional("value", default=AMOUNT): vol.In(list(KINDS)),
        vol.Optional("first_day", description=f"{DAY}; today if omitted"): str,
        vol.Optional("last_day", description=f"{DAY}, included; the same day if omitted"): str,
        vol.Optional("compare_first_day", description=DAY): str,
        vol.Optional("compare_last_day", description=DAY): str,
        vol.Optional("device"): str,
    })
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=False)

    async def read(self, pod, args):
        span = self.span(args.get("first_day"), args.get("last_day")) if args.get("first_day") else None
        against = self.span(args["compare_first_day"], args.get("compare_last_day")) if args.get("compare_first_day") else None
        return {"say": await self.coordinator.management.energy.ask(
            pod, Question(args["topic"], args.get("value", AMOUNT), span, against, args.get("device") or ""))}

    @staticmethod
    def span(first: str, last: str | None) -> Span:
        begin, end = named_day(first), named_day(last or first)
        if begin is None or end is None or end < begin:
            raise InvalidPeriod("invalid period")
        today = dt_util.now().date()
        if begin == end:
            named = {0: "heute", 1: "gestern", 2: "vorgestern", -1: "morgen"}.get((today - begin).days, f"am {begin.day}.{begin.month}.")
            return day(begin, named)
        return Span(begin, end + timedelta(days=1), f"vom {begin.day}.{begin.month}. bis zum {end.day}.{end.month}.")
