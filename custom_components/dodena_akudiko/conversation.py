"""Conversation agent of the pods: simple commands at once, the rest by a language model."""
from __future__ import annotations

import logging
from typing import Literal

from homeassistant.components import conversation
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import MATCH_ALL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er, intent
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import voice_log
from .const import AGENT_OPTION, CONFIRMED, DENIED, DOMAIN
from .dodena.inventory import QUESTION
from .dodena.sentences import confirmed, declined
from .policy import Denied
from .sentences import LIGHT_TOPIC, alarm_command, alert_command, call_command, light_command
from .thermostat import known_preset
from .thermostat_sentences import room_names, thermostat_command

_LOGGER = logging.getLogger(__name__)
UNIQUE_ID = "conversation"
HIDDEN = "(persönliche Werte, nicht gespeichert)"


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
        pod = user_input.device_id
        voice_log.write(self.coordinator, pod, f"Erkannt: {user_input.text!r}")
        private_talk = self.coordinator.management.private_talk
        private_talk.begin(pod)
        answer = await self.own_answer(user_input)
        if answer is None:
            if self.model:
                about_light = LIGHT_TOPIC.search(user_input.text.casefold())
                if about_light:
                    self.coordinator.light_requests.add(pod)
                scope, outcomes, speech = self.coordinator.management.scope, self.coordinator.management.outcomes, None
                registered = pod in self.coordinator.options.get("pods", {})
                if registered:
                    scope.begin(pod, user_input.text, confirmed(user_input.text))
                    outcomes.begin(pod)
                try:
                    result = await self.ask_model(user_input)
                    speech = result.response.speech.get("plain", {}).get("speech")
                finally:
                    scope.end(pod, speech)
                    answer = outcomes.end(pod, speech)
                    if about_light:
                        self.coordinator.light_requests.discard(pod)
                if registered and answer != speech:
                    speech = answer
                    result.response.async_set_speech(speech)
                self.check_question(pod, speech)
                private = private_talk.remember(
                    user_input.conversation_id, result.conversation_id, private_talk.end(pod))
                voice_log.write(self.coordinator, pod,
                                f"Antwort des Sprachmodells: {HIDDEN if private else repr(speech)}")
                return result
            answer = "In AKUDIKO ist kein Sprachmodell ausgewählt."
        # The markers for the pod do not belong into the history of the language model.
        note = {CONFIRMED: "Erledigt.", DENIED: "Abgelehnt."}.get(answer, answer)
        if private_talk.end(pod):
            note = HIDDEN
        voice_log.write(self.coordinator, pod, f"Antwort von AKUDIKO ohne Sprachmodell: {note!r}")
        chat_log.async_add_assistant_content_without_tools(
            conversation.AssistantContent(agent_id=user_input.agent_id, content=note))
        response = intent.IntentResponse(language=user_input.language)
        response.async_set_speech(answer)
        return conversation.ConversationResult(response=response, conversation_id=chat_log.conversation_id)

    async def own_answer(self, user_input: conversation.ConversationInput) -> str | None:
        """Answer for the pod, or None if the language model has to decide."""
        pod = user_input.device_id
        if pod not in self.coordinator.options.get("pods", {}):
            return None
        try:
            if (reply := await self.confirm_booking(pod, user_input.text)) is not None:
                return reply
            if (start := alert_command(user_input.text)) is not None:
                return await self.coordinator.management.crew.red_alert(pod, start) or self.done(pod)
            if command := light_command(user_input.text):
                return await self.switch_lights(pod, *command, user_input.context)
            if (command := thermostat_command(user_input.text)) and (
                    reply := await self.set_thermostat(pod, *command, user_input.context)) is not None:
                return reply
            if command := alarm_command(user_input.text):
                return await self.set_alarm(pod, *command)
            if name := call_command(user_input.text):
                # "Kannst du Lukas anrufen" names nobody; the model understands it.
                if self.model is None or self.coordinator.management.calls.known(name):
                    return self.call(pod, name)
            if (reply := await self.coordinator.management.dodena.answer(pod, user_input.text)) is not None:
                return self.done(pod) if reply == CONFIRMED else reply
        except (Denied, HomeAssistantError, TimeoutError) as err:
            _LOGGER.warning("Command of an AKUDIKO could not be carried out: %s", err or type(err).__name__)
            await self.coordinator.deny_voice(pod, user_input.context)
            return DENIED
        return None

    async def confirm_booking(self, pod: str, text: str) -> str | None:
        """Yes books what was asked last. Every other sentence cancels it and is answered as usual."""
        inventory = self.coordinator.management.dodena.inventory
        if not inventory.pending(pod):
            return None
        if not confirmed(text):
            inventory.discard(pod)
            return "Nicht gebucht." if declined(text) else None
        reply = await inventory.confirm(pod)
        return self.done(pod) if reply == CONFIRMED else reply

    def check_question(self, pod: str, speech: str | None) -> None:
        """A yes counts only for the question that was really asked."""
        inventory = self.coordinator.management.dodena.inventory
        if inventory.pending(pod) and QUESTION not in (speech or ""):
            inventory.discard(pod)

    async def switch_lights(self, pod: str, operation: str, names: list[str], context) -> str | None:
        room = next((name for name in names if self.is_room(name)), None)
        if names and room is None:
            return None
        if problem := self.coordinator.pod_problem(pod):
            return problem
        if await self.coordinator.room_lights(pod, operation, room, context):
            return self.done(pod)
        return self.coordinator.light_problem(pod, room)

    async def set_thermostat(self, pod: str, operation: str, value: object, room: str | None, context) -> str | None:
        """None if the language model has to find out which room or setting is meant."""
        if room is not None:
            room = next((name for name in room_names(room) if self.is_room(name)), None)
            if room is None:
                return None
        if operation == "set_preset_mode" and not known_preset(str(value)):
            return None
        reply = await self.coordinator.management.thermostats.control(pod, operation, value, room, context)
        return self.done(pod) if reply == CONFIRMED else reply

    async def set_alarm(self, pod: str, slot: int | None, operation: str, minute: int | None) -> str:
        alarms = self.coordinator.management.alarms
        text = await (alarms.set(pod, slot, minute) if operation == "set" else alarms.switch(pod, slot, operation == "on"))
        return text or self.done(pod)

    def call(self, pod: str, name: str) -> str:
        # Names are spoken in lower case after parsing.
        problem = self.coordinator.management.calls.place(pod, name)
        return problem[0].upper() + problem[1:] if problem else self.done(pod)

    def done(self, pod: str) -> str:
        _, tone = self.coordinator.surroundings(pod)
        return CONFIRMED if tone else "Erledigt."

    def is_room(self, name: str) -> bool:
        try:
            self.coordinator.area_by_name(name)
        except Denied:
            return False
        return True

    async def ask_model(self, user_input: conversation.ConversationInput) -> conversation.ConversationResult:
        talk = self.coordinator.management.private_talk.model_talk(user_input.device_id, user_input.conversation_id)
        return await conversation.async_converse(
            self.hass, user_input.text, talk, user_input.context,
            language=user_input.language, agent_id=self.model, device_id=user_input.device_id,
            satellite_id=user_input.satellite_id, extra_system_prompt=user_input.extra_system_prompt)
