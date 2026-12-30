"""Tool of the language model for connections by bus and train."""
import probatio as vol
from homeassistant.helpers import llm
from homeassistant.util import dt as dt_util

from .dodena_tools import AnswerTool
from .transit_sentences import HOME, Trip

PROMPT_TRANSIT = (" For buses, trains and when somebody has to leave for them call akudiko_transit without akudiko_list. "
                  "Never invent or remember departures.")
TIME = "local time as YYYY-MM-DDTHH:MM"
CORRECT_TIME = {"result": f"invalid time; give the {TIME}"}


class TransitTool(AnswerTool):
    name = "akudiko_transit"
    description = (
        "Next connection by public transport. destination and origin are places as the user said them, without articles, or home. "
        "Omit origin if the user named none; then the way begins at home. person is only a named person whose way it is. "
        f"time is the earliest departure, or the latest arrival with arrive_by ({TIME}); omit it for the next connection."
    )
    parameters = vol.Schema({
        vol.Required("destination"): vol.All(str, vol.Length(min=1, max=80)),
        vol.Optional("origin"): vol.All(str, vol.Length(max=80)),
        vol.Optional("person"): vol.All(str, vol.Length(max=40)),
        vol.Optional("time"): str,
        vol.Optional("arrive_by", default=False): bool,
        vol.Optional("bus_only", default=False): bool,
    })
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=True)

    async def ask(self, pod, args):
        transit, at = self.coordinator.management.transit, None
        if args.get("time"):
            if (at := dt_util.parse_datetime(args["time"])) is None:
                return CORRECT_TIME
            at = at.replace(tzinfo=at.tzinfo or dt_util.get_default_time_zone())
        person = args.get("person") or ""
        if person and transit.person(person) is None:
            return {"result": "unknown person"}
        destination, origin = (self.place(args.get(key) or "") for key in ("destination", "origin"))
        trip = Trip(destination, "" if origin == HOME else origin, person, at, bool(args.get("arrive_by")), bool(args.get("bus_only")))
        return {"say": await transit.ask(pod, trip)}

    @staticmethod
    def place(name: str) -> str:
        name = " ".join(name.split())
        return HOME if name.casefold() in ("home", "zuhause", "zu hause", "nach hause", "daheim") else name
