"""Tool of the language model for the radio of the requesting device."""
import probatio as vol
from homeassistant.helpers import llm

from .const import CONFIRMED
from .dodena_tools import AnswerTool
from .radio_sentences import RadioOrder, meant

PROMPT_RADIO = (" For the radio of the requesting device and its stations use akudiko_radio without akudiko_list; other players in "
                "the room are entities of akudiko_list.")


class RadioTool(AnswerTool):
    name = "akudiko_radio"
    description = (
        "Radio of the requesting device: play the station named in station, or the last one without a name, stop it, turn to the "
        "next or previous station, or read the names of all stations and what is playing with status. Songs, artists and other "
        "stations than those of status are not available; say so if asked."
    )
    parameters = vol.Schema({
        vol.Required("operation"): vol.In(["play", "stop", "next", "previous", "status"]),
        vol.Optional("station"): str,
    })
    annotations = llm.ToolAnnotations(read_only=False, destructive=False, idempotent=False, open_world=False)

    async def ask(self, pod, args):
        radio, operation = self.coordinator.management.radio, args["operation"]
        self.coordinator.verify_origin(pod)
        await radio.ready()
        stations = {station.name: station for station in radio.of(pod)}
        on = pod in radio.on or radio.playing(pod)
        if operation == "status":
            current = radio.current(pod)
            return {"stations": list(stations), "playing": current.name if on and current else None}
        if operation == "play" and (name := args.get("station")):
            if not (found := meant(name, stations)):
                return {"result": "unknown station", "stations": list(stations)}
            answer = await radio.start(pod, stations[found])
        else:
            answer = await radio.carry_out(pod, RadioOrder(operation), on)
        return None if answer == CONFIRMED else {"say": answer}
