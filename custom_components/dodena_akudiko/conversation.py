"""Conversation agent of the pods: simple commands at once, the rest by a language model."""
from __future__ import annotations

from dataclasses import replace
import logging
from typing import Literal

from homeassistant.components import conversation
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import MATCH_ALL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er, intent
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import voice_log
from .calendar_sentences import calendar_question, entered
from .const import AGENT_OPTION, CONFIRMED, DENIED, DOMAIN, REASON_NAME, UNCLEAR
from .dodena.sentences import confirmed, declined
from .light_sentences import light_setting
from .policy import Denied
from .refusal import NOT_UNDERSTOOD, NOT_UNDERSTOOD_NOTICE, Refusal, notice_of
from .reminder_sentences import Order, reminder_order
from .sentences import (LIGHT_TOPIC, alarm_command, alert_command, call_command, is_question, light_command,
                        nearly_red_alert, ringing_command)
from .thermostat import known_preset
from .thermostat_sentences import room_names, thermostat_command
from .voice_code import REQUIRED, spoken_code

_LOGGER = logging.getLogger(__name__)
UNIQUE_ID = "conversation"
HIDDEN = "(persönliche Werte, nicht gespeichert)"


def own_agent(hass: HomeAssistant) -> str | None:
    return er.async_get(hass).async_get_entity_id("conversation", DOMAIN, UNIQUE_ID)


def selectable(hass: HomeAssistant, entity_id: str) -> bool:
    """A language model; the built-in agent would bypass the rules for rooms."""
    return (entity_id.startswith("conversation.") and hass.states.get(entity_id) is not None
            and entity_id not in {own_agent(hass), conversation.HOME_ASSISTANT_AGENT})


def replace_question(chat_log: conversation.ChatLog, text: str) -> None:
    """Take the last words of the user out of the talk, which the language model may read later."""
    for number, content in reversed(list(enumerate(chat_log.content))):
        if content.role == "user":
            chat_log.content[number] = replace(content, content=text)
            return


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
        pod, management = user_input.device_id, self.coordinator.management
        if code := spoken_code(user_input.text):
            # Neither the model nor any log may ever get the code.
            voice_log.write(self.coordinator, pod, "Erkannt: (Autorisierungscode)")
            answer, question = await management.codes.redeem(pod, code) if self.registered(pod) else (DENIED, None)
            replace_question(chat_log, question or "(Autorisierung)")
            if question is None:
                return await self.say(user_input, chat_log, answer)
            user_input = replace(user_input, text=question)
        voice_log.write(self.coordinator, pod, f"Erkannt: {user_input.text!r}")
        management.private_talk.begin(pod)
        management.codes.begin(pod)
        answer = await self.own_answer(user_input)
        if answer is None:
            if self.model:
                return await self.model_answer(user_input)
            answer = "In AKUDIKO ist kein Sprachmodell ausgewählt."
        return await self.say(user_input, chat_log, answer)

    def registered(self, pod: str | None) -> bool:
        return pod in self.coordinator.options.get("pods", {})

    async def say(self, user_input: conversation.ConversationInput, chat_log: conversation.ChatLog,
                  answer: str) -> conversation.ConversationResult:
        """Answer of AKUDIKO itself."""
        pod, management = user_input.device_id, self.coordinator.management
        if answer == REQUIRED:
            management.codes.keep(pod, user_input.text)
        notice = answer.notice if isinstance(answer, Refusal) else ""
        if isinstance(answer, Refusal) and await self.show_reason(pod, notice):
            answer = DENIED
        # The markers for the pod do not belong into the history of the language model.
        note = {CONFIRMED: "Erledigt.", DENIED: "Abgelehnt."}.get(answer, answer)
        if management.private_talk.end(pod):
            note = HIDDEN
        voice_log.write(self.coordinator, pod,
                        f"Antwort von AKUDIKO ohne Sprachmodell: {note!r}{f' ({notice})' if notice else ''}")
        chat_log.async_add_assistant_content_without_tools(
            conversation.AssistantContent(agent_id=user_input.agent_id, content=note))
        response = intent.IntentResponse(language=user_input.language)
        response.async_set_speech(answer)
        return conversation.ConversationResult(response=response, conversation_id=chat_log.conversation_id,
                                               continue_conversation=self.expects_answer(pod, answer))

    async def model_answer(self, user_input: conversation.ConversationInput) -> conversation.ConversationResult:
        """Answer of the language model, corrected by what really happened."""
        pod, management = user_input.device_id, self.coordinator.management
        registered, speech, notice = self.registered(pod), None, ""
        about_light = LIGHT_TOPIC.search(user_input.text.casefold())
        if about_light:
            self.coordinator.light_requests.add(pod)
        if registered:
            management.scope.begin(pod, user_input.text, confirmed(user_input.text))
            management.outcomes.begin(pod)
        try:
            result = await self.ask_model(user_input)
            speech = result.response.speech.get("plain", {}).get("speech")
        finally:
            management.scope.end(pod, speech)
            answer, notice = management.outcomes.end(pod, speech, is_question(user_input.text))
            if about_light:
                self.coordinator.light_requests.discard(pod)
        if registered:
            if pod in management.codes.requested:
                answer = REQUIRED
                management.codes.keep(pod, user_input.text)
            elif asked := management.calendar.asked(pod) or management.dodena.inventory.asked(pod):
                # Asked in these words, whatever the model made of them: only then a yes has a clear meaning.
                answer, notice = asked, ""
            if answer == UNCLEAR:
                notice = NOT_UNDERSTOOD_NOTICE
                answer = DENIED if await self.show_reason(pod, notice) else NOT_UNDERSTOOD
            elif notice:
                await self.show_reason(pod, notice)
            if answer != speech:
                speech = answer
                result.response.async_set_speech(speech)
            result.continue_conversation = result.continue_conversation or self.expects_answer(pod, speech)
        elif answer == UNCLEAR:
            speech = NOT_UNDERSTOOD
            result.response.async_set_speech(speech)
        self.check_question(pod, speech)
        private = management.private_talk.remember(
            pod, user_input.conversation_id, result.conversation_id, management.private_talk.end(pod))
        voice_log.write(self.coordinator, pod, f"Antwort des Sprachmodells: {HIDDEN if private else repr(speech)}"
                                               f"{f' ({notice})' if notice else ''}")
        return result

    def expects_answer(self, pod: str | None, speech: str | None) -> bool:
        """The device listens again after a question for the code or for a confirmation."""
        return speech == REQUIRED or any(question.pending(pod) and question.question in (speech or "")
                                         for question in self.confirmations())

    async def show_reason(self, pod: str | None, notice: str) -> bool:
        """Send the reason of a refusal to the display. False if the firmware cannot show one."""
        management = self.coordinator.management
        if not self.registered(pod) or not management.offers(pod, "text", REASON_NAME):
            return False
        try:
            await management.set_pod_entity(pod, "text", REASON_NAME, "set_value", value=notice)
        except (Denied, HomeAssistantError, TimeoutError):
            _LOGGER.debug("The reason of a refusal could not be shown")
        return True

    async def own_answer(self, user_input: conversation.ConversationInput) -> str | None:
        """Answer for the pod, or None if the language model has to decide."""
        pod = user_input.device_id
        if pod not in self.coordinator.options.get("pods", {}):
            return None
        try:
            if (reply := await self.confirm_question(pod, user_input.text)) is not None:
                return reply
            alarms = self.coordinator.management.alarms
            if (command := ringing_command(user_input.text)) and alarms.ringing(pod):
                await alarms.answer(pod, command == "snooze")
                return self.done(pod)
            if (start := alert_command(user_input.text)) is not None:
                return await self.coordinator.management.crew.red_alert(pod, start) or self.done(pod)
            if command := light_command(user_input.text):
                return await self.switch_lights(pod, *command, user_input.context)
            if command := light_setting(user_input.text):
                return await self.set_lights(pod, *command, user_input.context)
            if (command := thermostat_command(user_input.text)) and (
                    reply := await self.set_thermostat(pod, *command, user_input.context)) is not None:
                return reply
            if order := reminder_order(user_input.text, dt_util.now()):
                return await self.remind(pod, order)
            if command := alarm_command(user_input.text):
                return await self.set_alarm(pod, *command)
            if name := call_command(user_input.text):
                # "Kannst du Lukas anrufen" names nobody; the model understands it.
                if self.model is None or self.coordinator.management.calls.known(name):
                    return self.call(pod, name)
            if (reply := await self.coordinator.management.dodena.answer(pod, user_input.text)) is not None:
                return self.done(pod) if reply == CONFIRMED else reply
            if question := calendar_question(user_input.text, dt_util.now().date()):
                return await self.coordinator.management.calendar.answer(pod, question)
            if nearly_red_alert(user_input.text):
                return self.coordinator.management.alert_question.ask(pod)
        except (Denied, HomeAssistantError, TimeoutError) as err:
            _LOGGER.warning("Command of an AKUDIKO could not be carried out: %s", err or type(err).__name__)
            if await self.show_reason(pod, notice_of(err)):
                return DENIED
            await self.coordinator.deny_voice(pod, user_input.context)
            return DENIED
        return None

    def confirmations(self) -> tuple:
        """Everything that is carried out only after a spoken yes."""
        management = self.coordinator.management
        return management.dodena.inventory, management.calendar, management.alert_question

    async def confirm_question(self, pod: str, text: str) -> str | None:
        """Yes carries out what was asked last. Every other sentence cancels it and is answered as usual."""
        waiting = [question for question in self.confirmations() if question.pending(pod)]
        if not waiting:
            return None
        agreed = confirmed(text) or waiting[0] is self.coordinator.management.calendar and entered(text)
        if not agreed or len(waiting) > 1:
            for question in waiting:
                question.discard(pod)
            return waiting[0].declined if declined(text) else None
        reply = await waiting[0].confirm(pod)
        return self.done(pod) if reply == CONFIRMED else reply

    def check_question(self, pod: str, speech: str | None) -> None:
        """A yes counts only for the question that was really asked."""
        for question in self.confirmations():
            if question.pending(pod) and question.question not in (speech or ""):
                question.discard(pod)

    async def switch_lights(self, pod: str, operation: str, names: list[str], context) -> str | None:
        room = next((name for name in names if self.is_room(name)), None)
        if names and room is None:
            return None
        if problem := self.coordinator.pod_problem(pod):
            return problem
        if await self.coordinator.room_lights(pod, operation, room, context):
            return self.done(pod)
        return self.coordinator.light_problem(pod, room)

    async def set_lights(self, pod: str, setting, names: list[str], context) -> str | None:
        """Brightness or color; None if the language model has to find out which room is meant."""
        room = next((name for name in names if self.is_room(name)), None)
        if names and room is None:
            return None
        if problem := self.coordinator.pod_problem(pod):
            return problem
        return await self.coordinator.set_room_lights(pod, setting, room, context) or self.done(pod)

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

    async def remind(self, pod: str, order: Order) -> str:
        reminders = self.coordinator.management.personal_reminders
        if order.operation == "list":
            return await reminders.list(pod)
        if order.operation == "delete":
            return await reminders.delete(pod, order.about, order.everything)
        return await reminders.add(pod, order.about, order.due)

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
