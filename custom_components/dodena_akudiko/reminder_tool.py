"""Tool of the language model for reminders."""
from datetime import timedelta
import re

import probatio as vol
from homeassistant.helpers import llm
from homeassistant.util import dt as dt_util

from .dodena_tools import AnswerTool
from .knowledge_tools import CORRECT_PERIOD, TIME
from .periods import InvalidPeriod, local_time, named_day
from .policy import Denied

PROMPT_REMINDERS = (
    " For 'erinnere mich', 'sag mir Bescheid', 'gib mir Bescheid', 'melde dich' or a timer call akudiko_remind once with "
    "operation add. A timer is a reminder without about: ask for it with operation list and delete it with operation delete, never "
    "with akudiko_alarm. A reminder is no appointment and no alarm clock. For a condition of a device take entity_id from akudiko_list; "
    "if its possible states are not clear, call akudiko_read first. Reminders that repeat are not possible; say so if asked. If the time or the "
    "reason is missing, ask for it in plain German and never name an operation or a parameter."
)
TIMER = re.compile(r"^(?:an |für )?(?:den |einen |der |ein )?timer\b.*", re.IGNORECASE)
SUBJECTS = ("minutes", "at", "entity_id", "person")


class RemindTool(AnswerTool):
    name = "akudiko_remind"
    description = (
        "Remind the user once, list his open reminders or delete them. add needs exactly one of: minutes from now, at, "
        "entity_id with state, changes, above or below, or person with event. about is what the user wants to be reminded "
        "of, in German as continuation of 'Ich soll dich erinnern', for example 'an die Pizza' or 'daran, den Müll "
        "rauszubringen'; omit it for 'sag mir Bescheid, wenn'. For delete, about contains words of the reminder."
    )
    parameters = vol.Schema({
        vol.Required("operation"): vol.In(["add", "list", "delete", "delete_all"]),
        vol.Optional("about"): str,
        vol.Optional("minutes"): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=527040)),
        vol.Optional("at", description=TIME): str,
        vol.Optional("entity_id"): str,
        vol.Optional("state", description="state that has to be reached, for example off, on or finished"): str,
        vol.Optional("changes", default=False, description="any other state than now"): bool,
        vol.Optional("above"): vol.Coerce(float),
        vol.Optional("below"): vol.Coerce(float),
        vol.Optional("person", description="name, or ich for the user"): str,
        vol.Optional("event"): vol.In(["comes_home", "leaves_home"]),
        vol.Optional("whom", description="name of the person who shall be reminded, only if it is somebody else than the user"): str,
    })
    annotations = llm.ToolAnnotations(read_only=False, destructive=False, idempotent=False, open_world=False)

    async def ask(self, pod, args):
        reminders, operation, whom = self.coordinator.management.personal_reminders, args["operation"], args.get("whom", "")
        about = args.get("about", "")
        if operation == "list":
            return {"say": await reminders.list(pod)}
        if operation != "add":
            return {"say": await reminders.delete(pod, about, everything=operation == "delete_all")}
        self.coordinator.verify_origin(pod)
        about = TIMER.sub("", about)       # a timer names nothing, whatever the model writes
        if sum(args.get(subject) is not None for subject in SUBJECTS) != 1:
            return {"result": "nothing added", "correct": "Give exactly one of minutes, at, entity_id or person."}
        if args.get("minutes") is not None:
            return {"say": await reminders.add(pod, about, dt_util.now() + timedelta(minutes=args["minutes"]), name=whom)}
        if at := args.get("at"):
            if named_day(at) is not None:
                return {"say": "Um wie viel Uhr soll ich dich erinnern?"}
            try:
                return {"say": await reminders.add(pod, about, local_time(at), name=whom)}
            except InvalidPeriod:
                return CORRECT_PERIOD
        if person := args.get("person"):
            if "event" not in args:
                raise Denied("value missing")
            condition = reminders.conditions.of_person(pod, person, args["event"] == "comes_home")
        else:
            condition = reminders.conditions.of_entity(pod, args)
        if isinstance(condition, str):
            return {"say": condition}
        if known := condition.get("unknown"):
            return {"result": "nothing added, unknown state", "known": known}
        return {"say": await reminders.add(pod, about, condition=condition, name=whom)}
