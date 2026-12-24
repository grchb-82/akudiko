"""A restricted LLM API; the requesting device comes from HA's LLM context."""

from __future__ import annotations

import probatio as vol
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import llm

from .const import API_ID, DENIED, DOMAIN, NAME, SCREENS
from .coordinator import Coordinator
from .policy import Denied

PROMPT = (
    "This is the only permitted smart-home control API for AKUDIKO. "
    "For every device command or device-state question, first use akudiko_list. "
    "Only exact entity IDs returned for the originating pod may be used. "
    "Never infer or invent an ID, substitute another room, use groups, scripts, "
    "scenes or any alternative control route. If a request cannot be executed or "
    "answered, call akudiko_deny and return exactly AKUDIKO_DENIED with no other text. "
    "If any AKUDIKO tool returns AKUDIKO_DENIED, stop and return exactly that marker. "
    "Never request, repeat, redeem or process authorization codes; they are handled only by the local administrator interface. "
    "To show or open a page on the pod's display, for example 'zeige mir die Ortung' or "
    "'zeige mir die Temperatur', call akudiko_show directly without akudiko_list. "
    "If the user means the own person, for example 'zeige mir, wo ich bin' or 'zeige meine Ortung', "
    "call akudiko_show with page Ortung and own_location true. For spoken questions such as "
    "'wo bin ich' or 'wer bin ich', call akudiko_me. "
    "On successful control, briefly confirm in the user's language. "
    "General non-device questions can be answered normally."
)


class PodTool(llm.Tool):
    integration = DOMAIN

    def __init__(self, coordinator: Coordinator) -> None:
        self.coordinator = coordinator

    async def rejected(self, context: llm.LLMContext) -> llm.ToolResult:
        await self.coordinator.deny_voice(context.device_id, context.context)
        return llm.ToolResult(data={"result": DENIED}, error=True)


class ListTool(PodTool):
    name = "akudiko_list"
    description = "List permitted explicitly approved direct entities, names, rooms and their current states."
    parameters = vol.Schema({})
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=False)

    async def async_call(self, hass: HomeAssistant, tool_input: llm.ToolInput,
                         llm_context: llm.LLMContext) -> llm.ToolResult:
        try:
            return llm.ToolResult(data={"entities": self.coordinator.list_entities(llm_context.device_id)})
        except Denied:
            return await self.rejected(llm_context)


class ReadTool(PodTool):
    name = "akudiko_read"
    description = "Read one authorised entity, including current temperature and setpoint if available."
    parameters = vol.Schema({vol.Required("entity_id"): str})
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=False)

    async def async_call(self, hass: HomeAssistant, tool_input: llm.ToolInput,
                         llm_context: llm.LLMContext) -> llm.ToolResult:
        try:
            return llm.ToolResult(data=self.coordinator.get_state(
                llm_context.device_id, tool_input.tool_args["entity_id"]))
        except (Denied, KeyError):
            return await self.rejected(llm_context)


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

    async def async_call(self, hass: HomeAssistant, tool_input: llm.ToolInput,
                         llm_context: llm.LLMContext) -> llm.ToolResult:
        args = tool_input.tool_args
        try:
            wanted = ARGUMENTS.get(args["operation"])
            if set(args) - {"entity_id", "operation", wanted}:
                raise Denied("unexpected tool arguments")
            await self.coordinator.command(
                llm_context.device_id, args["entity_id"], args["operation"],
                value=args.get(wanted), context=llm_context.context)
        except (Denied, HomeAssistantError, KeyError):
            return await self.rejected(llm_context)
        return llm.ToolResult(data={"result": "ok"})


class ShowTool(PodTool):
    name = "akudiko_show"
    description = (
        "Open a page on the display of the requesting pod: Uhr (clock), Raumklima (room temperature), "
        "Wecker (alarm clock), Ortung (where persons and beacons are), "
        "Wetter (weather and forecast), Über (firmware version). "
        "own_location is only for Ortung and shows the person who is speaking."
    )
    parameters = vol.Schema({
        vol.Required("page"): vol.In(list(SCREENS)),
        vol.Optional("own_location", default=False): bool,
    })
    annotations = llm.ToolAnnotations(read_only=False, destructive=False, idempotent=True, open_world=False)

    async def async_call(self, hass: HomeAssistant, tool_input: llm.ToolInput,
                         llm_context: llm.LLMContext) -> llm.ToolResult:
        try:
            await self.coordinator.show_screen(llm_context.device_id, tool_input.tool_args["page"],
                                               tool_input.tool_args.get("own_location", False))
        except (Denied, HomeAssistantError, TimeoutError, KeyError):
            return await self.rejected(llm_context)
        return llm.ToolResult(data={"result": "ok"})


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

    async def async_call(self, hass: HomeAssistant, tool_input: llm.ToolInput,
                         llm_context: llm.LLMContext) -> llm.ToolResult:
        try:
            return llm.ToolResult(data=self.coordinator.own_location(llm_context.device_id))
        except Denied:
            return await self.rejected(llm_context)


class DenyTool(PodTool):
    name = "akudiko_deny"
    description = "Signal that a request could not be completed; play only the requesting pod's denial tone."
    parameters = vol.Schema({})

    async def async_call(self, hass: HomeAssistant, tool_input: llm.ToolInput,
                         llm_context: llm.LLMContext) -> llm.ToolResult:
        return await self.rejected(llm_context)


class AkudikoAPI(llm.API):
    def __init__(self, hass: HomeAssistant, coordinator: Coordinator) -> None:
        super().__init__(hass=hass, id=API_ID, name=NAME)
        self.coordinator = coordinator

    async def async_get_api_instance(self, llm_context: llm.LLMContext) -> llm.APIInstance:
        return llm.APIInstance(
            api=self, api_prompt=PROMPT, llm_context=llm_context,
            tools=[tool(self.coordinator) for tool in (ListTool, ReadTool, CommandTool, ShowTool, MeTool, DenyTool)],
        )
