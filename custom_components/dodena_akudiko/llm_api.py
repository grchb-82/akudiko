"""A restricted LLM API; the requesting device comes from HA's LLM context."""

from __future__ import annotations

import json
from datetime import datetime

import probatio as vol
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import llm
from homeassistant.util import dt as dt_util

from . import voice_log
from .const import API_ID, CONFIRMED, DENIED, DOMAIN, NAME, REASON_NAME, SCREENS
from .coordinator import Coordinator
from .light_settings import COLORS, STEP, LightSetting
from .policy import Denied
from .refusal import NOT_FOUND, Refusal, notice_of
from .voice_code import REQUIRED

PROMPT = (
    "This is the only permitted smart-home control API for AKUDIKO. "
    "For every device command or device-state question, first use akudiko_list; "
    "only for lights of a whole room call akudiko_lights or akudiko_light_setting directly. "
    "Only exact entity IDs returned for the originating pod may be used. "
    "Never infer or invent an ID, substitute another room, use unlisted groups, scripts, "
    "scenes or any alternative control route. If a command cannot be executed, "
    "call akudiko_deny and return exactly AKUDIKO_DENIED with no other text. "
    "If a question cannot be answered because no tool provides the data, answer exactly 'Dazu habe ich keine Daten.' "
    "The text comes from speech recognition and may contain misheard words. If it makes no sense as a question, "
    "a request or a remark, answer exactly AKUDIKO_UNCLEAR; never guess a command from it. "
    "If any AKUDIKO tool returns AKUDIKO_DENIED, stop and return exactly that marker. "
    "Never request, repeat, redeem or process authorization codes; they are handled only by the local administrator interface. "
    "Call akudiko_show only if the user explicitly asks to show or open something, for example "
    "'zeige mir die Ortung', 'zeige mir die Uhrzeit' or 'zeige mir die Temperatur'; akudiko_list is not needed then. "
    "Answer every other question only with speech, for example 'wie spät ist es', 'wie warm ist es' or 'wo ist Anna'. "
    "To show where somebody is, call akudiko_show with page Ortung and own_location true for the user's own person, "
    "for example 'zeige mir, wo ich bin', or with the name as person, for example 'zeige mir, wo Anna ist'. "
    "For spoken answers call akudiko_me for 'wo bin ich' or 'wer bin ich', and akudiko_where for other persons. "
    "For the alarm clocks of the pod use akudiko_alarm without akudiko_list. "
    "To call or phone a person or a room use akudiko_call without akudiko_list. "
    "If a tool returns say, answer with exactly that text. "
    "Never switch on a switch to fulfil a request about light, unless akudiko_list says used_as light. "
    "In answers never use the word pod; the device is called AKUDIKO. "
    "General non-device questions can be answered normally."
)
CONFIRM_BY_TONE = (
    " If a tool returned AKUDIKO_OK and the user asked nothing else, return exactly AKUDIKO_OK with no other text; "
    "the pod then plays a tone. This overrides all other instructions about confirmations and style."
)
CONFIRM_BY_SPEECH = " On successful control, briefly confirm in the user's language."


def prompt(room: str | None, tone: bool, now: datetime) -> str:
    """Instructions for one request from a pod."""
    text = PROMPT + (CONFIRM_BY_TONE if tone else CONFIRM_BY_SPEECH)
    if room:
        text += (f" The user is in the room {json.dumps(room, ensure_ascii=False)}. "
                 "Commands and questions without a room or a specific device name refer only to this room.")
    return f"{text} Today is {now:%A, %Y-%m-%d}. The local time is {now:%H:%M}."


class PodTool(llm.Tool):
    integration = DOMAIN

    def __init__(self, coordinator: Coordinator) -> None:
        self.coordinator = coordinator

    async def async_call(self, hass: HomeAssistant, tool_input: llm.ToolInput,
                         llm_context: llm.LLMContext) -> llm.ToolResult:
        """Carry out the tool and note call and outcome in the voice log."""
        result = await self.run(hass, tool_input, llm_context)
        outcome = {key: result.data[key] for key in ("result", "say") if key in result.data} or "ok"
        voice_log.write(self.coordinator, llm_context.device_id,
                        f"Werkzeug {tool_input.tool_name} {tool_input.tool_args}: {outcome}")
        return result

    async def rejected(self, context: llm.LLMContext, reason: object, *, by_rule: bool = True) -> llm.ToolResult:
        voice_log.write(self.coordinator, context.device_id,
                        f"Abgelehnt: {str(reason) or type(reason).__name__}")
        # While AKUDIKO waits for the answer of the model, that answer decides.
        by_rule = by_rule and str(reason) not in NOT_FOUND
        if not self.coordinator.management.outcomes.refused(context.device_id, notice_of(reason), by_rule=by_rule):
            await self.coordinator.deny_voice(context.device_id, context.context)
        return llm.ToolResult(data={"result": DENIED}, error=True)

    def told(self, context: llm.LLMContext, text: str) -> llm.ToolResult:
        """A finished sentence. A refusal is shown as such, and a missing code is asked for by AKUDIKO itself."""
        management = self.coordinator.management
        if text == REQUIRED:
            management.codes.requested.add(context.device_id)
        elif (isinstance(text, Refusal) and management.offers(context.device_id, "text", REASON_NAME)
              and management.outcomes.refused(context.device_id, text.notice)):
            voice_log.write(self.coordinator, context.device_id, f"Abgelehnt: {text}")
            return llm.ToolResult(data={"result": DENIED}, error=True)
        return llm.ToolResult(data={"say": text, **({"result": "not possible"} if isinstance(text, Refusal) else {})})

    def done(self, context: llm.LLMContext) -> llm.ToolResult:
        """The marker makes a pod play a tone; older firmware would read it aloud."""
        self.coordinator.management.outcomes.done(context.device_id)
        _, tone = self.coordinator.surroundings(context.device_id)
        return llm.ToolResult(data={"result": CONFIRMED if tone else "ok"})


class ListTool(PodTool):
    name = "akudiko_list"
    description = "List permitted explicitly approved direct entities, names, rooms and their current states."
    parameters = vol.Schema({})
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=False)

    async def run(self, hass: HomeAssistant, tool_input: llm.ToolInput,
                  llm_context: llm.LLMContext) -> llm.ToolResult:
        try:
            data = {"entities": self.coordinator.list_entities(llm_context.device_id)}
            if problem := self.coordinator.management.codes.locked_room(llm_context.device_id):
                return self.told(llm_context, problem)
            if hint := self.coordinator.management.scope.hint(llm_context.device_id):
                data["note"] = hint
            return llm.ToolResult(data=data)
        except Denied as err:
            return await self.rejected(llm_context, err)


class ReadTool(PodTool):
    name = "akudiko_read"
    description = "Read one authorised entity, including current temperature and setpoint if available."
    parameters = vol.Schema({vol.Required("entity_id"): str})
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=False)

    async def run(self, hass: HomeAssistant, tool_input: llm.ToolInput,
                  llm_context: llm.LLMContext) -> llm.ToolResult:
        try:
            return llm.ToolResult(data=self.coordinator.get_state(
                llm_context.device_id, tool_input.tool_args["entity_id"]))
        except (Denied, KeyError) as err:
            return await self.rejected(llm_context, err)


# Argument that belongs to an operation; turning on and off needs none.
ARGUMENTS = {"set_temperature": "temperature", "select_option": "option", "set_value": "value"}


class CommandTool(PodTool):
    name = "akudiko_control"
    description = (
        "Control exactly one authorised direct entity. turn_on and turn_off are "
        "for light/switch/input_boolean; set_temperature is for a climate entity and requires a Celsius "
        "temperature; select_option is for select/input_select and requires one of the options returned by "
        "akudiko_read; set_value is for number/input_number and requires a value."
    )
    parameters = vol.Schema({
        vol.Required("entity_id"): str,
        vol.Required("operation"): vol.In(["turn_on", "turn_off", *ARGUMENTS]),
        vol.Optional("temperature"): vol.Coerce(float),
        vol.Optional("option"): str,
        vol.Optional("value"): vol.Coerce(float),
    })
    annotations = llm.ToolAnnotations(read_only=False, destructive=False, idempotent=True, open_world=False)

    async def run(self, hass: HomeAssistant, tool_input: llm.ToolInput,
                  llm_context: llm.LLMContext) -> llm.ToolResult:
        args = tool_input.tool_args
        try:
            wanted = ARGUMENTS.get(args["operation"])
            if set(args) - {"entity_id", "operation", wanted}:
                raise Denied("unexpected tool arguments")
            await self.coordinator.command(
                llm_context.device_id, args["entity_id"], args["operation"],
                value=args.get(wanted), context=llm_context.context)
        except (Denied, HomeAssistantError, KeyError) as err:
            return await self.rejected(llm_context, err)
        return self.done(llm_context)


class LightsTool(PodTool):
    name = "akudiko_lights"
    description = (
        "Switch all released lights of one room on or off, for example 'Licht an'. Without a room the lights of "
        "the room in which the user is are switched. Set room only if the user names one. "
        "For a single named lamp use akudiko_control."
    )
    parameters = vol.Schema({
        vol.Required("operation"): vol.In(["turn_on", "turn_off"]),
        vol.Optional("room"): str,
    })
    annotations = llm.ToolAnnotations(read_only=False, destructive=False, idempotent=True, open_world=False)

    async def run(self, hass: HomeAssistant, tool_input: llm.ToolInput,
                  llm_context: llm.LLMContext) -> llm.ToolResult:
        args = tool_input.tool_args
        try:
            count = await self.coordinator.room_lights(
                llm_context.device_id, args["operation"], args.get("room"), llm_context.context)
        except (Denied, HomeAssistantError, KeyError) as err:
            return await self.rejected(llm_context, err)
        if not count:
            problem = self.coordinator.light_problem(llm_context.device_id, args.get("room"))
            return self.told(llm_context, problem)
        return self.done(llm_context)


class LightSettingTool(PodTool):
    name = "akudiko_light_setting"
    description = (
        "Brightness or color of lamps that are on or shall be switched on with it: of one lamp with entity_id from "
        "akudiko_list, otherwise of all lamps of the room in which the user is, or of room if the user named one. "
        "brightness is in percent. For 'heller' or 'dunkler' use change instead."
    )
    parameters = vol.Schema({
        vol.Optional("entity_id"): str,
        vol.Optional("room"): str,
        vol.Optional("brightness"): vol.All(vol.Coerce(int), vol.Range(min=0, max=100)),
        vol.Optional("change"): vol.In(["brighter", "darker"]),
        vol.Optional("color"): vol.In(list(COLORS)),
    })
    annotations = llm.ToolAnnotations(read_only=False, destructive=False, idempotent=False, open_world=False)

    async def run(self, hass: HomeAssistant, tool_input: llm.ToolInput,
                  llm_context: llm.LLMContext) -> llm.ToolResult:
        args, pod = tool_input.tool_args, llm_context.device_id
        setting = LightSetting(args.get("brightness"), {"brighter": STEP, "darker": -STEP}.get(args.get("change"), 0),
                               args.get("color"))
        try:
            if entity_id := args.get("entity_id"):
                await self.coordinator.command(pod, entity_id, "set_light", value=setting, context=llm_context.context)
                problem = None
            else:
                problem = await self.coordinator.set_room_lights(pod, setting, args.get("room"), llm_context.context)
        except (Denied, HomeAssistantError) as err:
            return await self.rejected(llm_context, err)
        return self.told(llm_context, problem) if problem else self.done(llm_context)


class AlarmTool(PodTool):
    name = "akudiko_alarm"
    description = (
        "Alarm clocks 1 to 3 of the requesting pod: set an alarm to a time of day, which also switches it on, "
        "switch it on or off, or read all alarms with status. Set number only if the user names one. "
        "time is HH:MM in 24 hours and required for set. Weekdays and dates cannot be changed; say so if asked."
    )
    parameters = vol.Schema({
        vol.Required("operation"): vol.In(["set", "on", "off", "status"]),
        vol.Optional("number"): vol.All(vol.Coerce(int), vol.Range(min=1, max=3)),
        vol.Optional("time"): vol.All(str, vol.Match(r"^([01]?\d|2[0-3]):[0-5]\d$")),
    })
    annotations = llm.ToolAnnotations(read_only=False, destructive=False, idempotent=True, open_world=False)

    async def run(self, hass: HomeAssistant, tool_input: llm.ToolInput,
                  llm_context: llm.LLMContext) -> llm.ToolResult:
        args, pod = tool_input.tool_args, llm_context.device_id
        alarms, operation, slot = self.coordinator.management.alarms, args["operation"], args.get("number")
        try:
            if operation == "status":
                return llm.ToolResult(data={"alarms": alarms.status(pod)})
            if operation == "set":
                hours, minutes = args["time"].split(":")
                text = await alarms.set(pod, slot, int(hours) * 60 + int(minutes))
            else:
                text = await alarms.switch(pod, slot, operation == "on")
        except (Denied, HomeAssistantError, TimeoutError, KeyError) as err:
            return await self.rejected(llm_context, err)
        return llm.ToolResult(data={"result": "ok", "say": text}) if text else self.done(llm_context)


class ShowTool(PodTool):
    name = "akudiko_show"
    description = (
        "Only on explicit request, open a page on the display of the requesting pod: Uhr (clock), Raumklima (room temperature), "
        "Wecker (alarm clock), Ortung (where persons and beacons are), "
        "Wetter (weather and forecast), Warnungen (official warnings of NINA), "
        "Mathemarch (learning plan of the children), Kalender (appointments of the family), Anker (reception of the beacons), "
        "Mikrofontest (microphone test), Über (firmware version and settings). "
        "Only for Ortung: own_location shows the person who is speaking, person shows the named one."
    )
    parameters = vol.Schema({
        vol.Required("page"): vol.In(list(SCREENS)),
        vol.Optional("own_location", default=False): bool,
        vol.Optional("person"): str,
    })
    annotations = llm.ToolAnnotations(read_only=False, destructive=False, idempotent=True, open_world=False)

    async def run(self, hass: HomeAssistant, tool_input: llm.ToolInput,
                  llm_context: llm.LLMContext) -> llm.ToolResult:
        try:
            await self.coordinator.show_screen(llm_context.device_id, tool_input.tool_args["page"],
                                               tool_input.tool_args.get("own_location", False),
                                               tool_input.tool_args.get("person"))
        except (Denied, HomeAssistantError, TimeoutError, KeyError) as err:
            return await self.rejected(llm_context, err)
        return self.done(llm_context)


class MeTool(PodTool):
    name = "akudiko_me"
    description = (
        "Name, room and deck of the person who is presumably speaking, derived from the beacon closest "
        "to the requesting pod. Without a received beacon, say that no beacon is received. "
        "If unsure is true, say that the person is presumably there, in German for example "
        "'Du bist vermutlich in der Küche.'"
    )
    parameters = vol.Schema({})
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=False)

    async def run(self, hass: HomeAssistant, tool_input: llm.ToolInput,
                  llm_context: llm.LLMContext) -> llm.ToolResult:
        try:
            return llm.ToolResult(data=self.coordinator.own_location(llm_context.device_id))
        except Denied as err:
            return await self.rejected(llm_context, err)


class WhereTool(PodTool):
    name = "akudiko_where"
    description = (
        "Tell where a named person is, for example 'wo ist Anna'. The result contains a room, or a place: "
        "zuhause, unterwegs or the name of a zone. Say it in one natural sentence, for example "
        "'Anna ist in der Küche.' or 'Anna ist auf der Arbeit.', without the word zone. If unsure is true, say "
        "'vermutlich'. If place is null, say that the location is not known. For an unknown person, say so."
    )
    parameters = vol.Schema({vol.Required("person"): str})
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=False)

    async def run(self, hass: HomeAssistant, tool_input: llm.ToolInput,
                  llm_context: llm.LLMContext) -> llm.ToolResult:
        try:
            return llm.ToolResult(data=self.coordinator.person_location(
                llm_context.device_id, tool_input.tool_args["person"]))
        except (Denied, KeyError) as err:
            return await self.rejected(llm_context, err)


class CallTool(PodTool):
    name = "akudiko_call"
    description = (
        "Only if the user explicitly asks to call or phone somebody: start a voice call from the requesting pod "
        "to a person or to the pod of a room. Give only the name of the person or room as target. "
        "The other side has to accept the call."
    )
    parameters = vol.Schema({vol.Required("target"): str})
    annotations = llm.ToolAnnotations(read_only=False, destructive=False, idempotent=False, open_world=False)

    async def run(self, hass: HomeAssistant, tool_input: llm.ToolInput,
                  llm_context: llm.LLMContext) -> llm.ToolResult:
        try:
            problem = self.coordinator.management.calls.place(llm_context.device_id, tool_input.tool_args["target"])
        except (Denied, HomeAssistantError, KeyError) as err:
            return await self.rejected(llm_context, err)
        if problem:
            return llm.ToolResult(data={"result": "not possible", "say": problem[0].upper() + problem[1:]})
        return self.done(llm_context)


class DenyTool(PodTool):
    name = "akudiko_deny"
    description = "Signal that a request could not be completed; play only the requesting pod's denial tone."
    parameters = vol.Schema({})

    async def run(self, hass: HomeAssistant, tool_input: llm.ToolInput,
                  llm_context: llm.LLMContext) -> llm.ToolResult:
        return await self.rejected(llm_context, "the model declined the request", by_rule=False)


class AkudikoAPI(llm.API):
    def __init__(self, hass: HomeAssistant, coordinator: Coordinator) -> None:
        super().__init__(hass=hass, id=API_ID, name=NAME)
        self.coordinator = coordinator

    async def async_get_api_instance(self, llm_context: llm.LLMContext) -> llm.APIInstance:
        room, tone = self.coordinator.surroundings(llm_context.device_id)
        return llm.APIInstance(
            api=self, api_prompt=prompt(room, tone, dt_util.now()), llm_context=llm_context,
            tools=[tool(self.coordinator) for tool in (
                ListTool, ReadTool, CommandTool, LightsTool, LightSettingTool, AlarmTool, ShowTool, MeTool, WhereTool,
                CallTool, DenyTool)],
        )
