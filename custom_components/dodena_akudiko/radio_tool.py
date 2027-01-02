"""Tool of the language model for the radio of the requesting device."""
import probatio as vol
from homeassistant.helpers import llm

from .const import CONFIRMED
from .dodena_tools import AnswerTool
from .own_volume import STEP_PERCENT
from .policy import Denied
from .radio_sentences import RadioOrder, meant

OPERATIONS = ("play", "stop", "next", "previous", "louder", "quieter", "set_volume", "status")
PROMPT_RADIO = (" For the radio of the requesting device and its stations use akudiko_radio without akudiko_list; other players in "
                "the room are entities of akudiko_list.")


class RadioTool(AnswerTool):
    name = "akudiko_radio"
    description = (
        "Radio of the requesting device: play the station named in station, or the last one without a name, stop it, turn to the "
        "next or previous station, set_volume to percent, louder or quieter by percent ('um 20 Prozent lauter'), or read the names of all stations and what is playing with status. Songs, artists and other "
        "stations than those of status are not available; say so if asked. For 'Radio an, 15 Prozent' use play together with percent."
    )
    parameters = vol.Schema({
        vol.Required("operation"): vol.In(OPERATIONS),
        vol.Optional("station"): str,
        vol.Optional("percent"): vol.All(vol.Coerce(int), vol.Range(min=0, max=100)),
    })
    annotations = llm.ToolAnnotations(read_only=False, destructive=False, idempotent=False, open_world=False)

    async def ask(self, pod, args):
        try:
            # The model sometimes invents an operation, which must not be taken for another one.
            args = self.parameters(args)
        except vol.Invalid as err:
            raise Denied("unsupported operation") from err
        radio, operation = self.coordinator.management.radio, args["operation"]
        self.coordinator.verify_origin(pod)
        percent = args.get("percent")
        if operation == "set_volume":
            if percent is None:
                raise Denied("value missing")
            return self.result(await radio.volume(pod, RadioOrder("set volume", value=percent)))
        if operation in ("louder", "quieter"):
            steps = (percent or STEP_PERCENT) / STEP_PERCENT
            return self.result(await radio.volume(pod, RadioOrder("change volume", value=steps if operation == "louder" else -steps)))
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
            if answer == CONFIRMED and percent is not None:
                answer = await radio.at_level(pod, percent)
        else:
            answer = await radio.carry_out(pod, RadioOrder(operation, value=percent if operation == "play" else None), on)
        return self.result(answer)

    @staticmethod
    def result(answer: str) -> dict | None:
        return None if answer == CONFIRMED else {"say": answer}
