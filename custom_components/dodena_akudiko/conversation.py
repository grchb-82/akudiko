"""Conversation agent of the pods: simple commands at once, the rest by a language model."""
from __future__ import annotations

from typing import Literal

from homeassistant.components import conversation
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import MATCH_ALL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er, intent
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import AGENT_OPTION, CONFIRMED, DENIED, DOMAIN
from .policy import Denied
from .sentences import light_command

UNIQUE_ID = "conversation"


def own_agent(hass: HomeAssistant) -> str | None:
    return er.async_get(hass).async_get_entity_id("conversation", DOMAIN, UNIQUE_ID)


def selectable(hass: HomeAssistant, entity_id: str) -> bool:
    """A language model; the built-in agent would bypass the rules for rooms."""
    return (entity_id.startswith("conversation.") and hass.states.get(entity_id) is not None
            and entity_id not in {own_agent(hass), conversation.HOME_ASSISTANT_AGENT})


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([AkudikoAgent(entry.runtime_data)])


class AkudikoAgent(conversation.ConversationEntity):
    _attr_name = "AKUDIKO"
    _attr_unique_id = UNIQUE_ID

    def __init__(self, coordinator) -> None:
        self.coordinator = coordinator

    @property
    def supported_languages(self) -> list[str] | Literal["*"]:
        return MATCH_ALL

    @property
    def model(self) -> str | None:
        """Language model selected in the options."""
        agent = self.coordinator.options.get(AGENT_OPTION)
        return agent if agent and selectable(self.hass, agent) else None

    @property
    def supports_streaming(self) -> bool:
        agent = conversation.async_get_agent(self.hass, self.model) if self.model else None
        return bool(getattr(agent, "supports_streaming", False))

    async def _async_handle_message(self, user_input: conversation.ConversationInput,
                                    chat_log: conversation.ChatLog) -> conversation.ConversationResult:
        answer = await self.switch_lights(user_input)
        if answer is None:
            if self.model:
                return await self.ask_model(user_input)
            answer = "In AKUDIKO ist kein Sprachmodell ausgewählt."
        # The markers for the pod do not belong into the history of the language model.
        note = {CONFIRMED: "Erledigt.", DENIED: "Abgelehnt."}.get(answer, answer)
        chat_log.async_add_assistant_content_without_tools(
            conversation.AssistantContent(agent_id=user_input.agent_id, content=note))
        response = intent.IntentResponse(language=user_input.language)
        response.async_set_speech(answer)
        return conversation.ConversationResult(response=response, conversation_id=chat_log.conversation_id)

    async def switch_lights(self, user_input: conversation.ConversationInput) -> str | None:
        """Answer for the pod, or None if the language model has to decide."""
        command, pod = light_command(user_input.text), user_input.device_id
        if command is None or pod not in self.coordinator.options.get("pods", {}):
            return None
        operation, names = command
        room = next((name for name in names if self.is_room(name)), None)
        if names and room is None:
            return None
        try:
            count = await self.coordinator.room_lights(pod, operation, room, user_input.context)
        except (Denied, HomeAssistantError):
            await self.coordinator.deny_voice(pod, user_input.context)
            return DENIED
        if not count:
            return None        # perhaps a lamp that is registered as a switch
        _, tone = self.coordinator.surroundings(pod)
        return CONFIRMED if tone else "Erledigt."

    def is_room(self, name: str) -> bool:
        try:
            self.coordinator.area_by_name(name)
        except Denied:
            return False
        return True

    async def ask_model(self, user_input: conversation.ConversationInput) -> conversation.ConversationResult:
        return await conversation.async_converse(
            self.hass, user_input.text, user_input.conversation_id, user_input.context,
            language=user_input.language, agent_id=self.model, device_id=user_input.device_id,
            satellite_id=user_input.satellite_id, extra_system_prompt=user_input.extra_system_prompt)
