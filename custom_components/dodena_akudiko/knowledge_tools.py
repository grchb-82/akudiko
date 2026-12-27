"""Tools of the language model for past values and for the calendar."""
import probatio as vol
from homeassistant.helpers import llm

from .dodena.soma import Soma
from .dodena_tools import AnswerTool
from .periods import InvalidPeriod, PastDay

PROMPT_HISTORY = (
    " For questions about the past (yesterday, last week, since when, how long, when was it last) call akudiko_history; "
    "take the entity ID from akudiko_list. Never answer them from the current state."
)
PROMPT_CALENDAR = (
    " For appointments, birthdays, holidays and the waste collection call akudiko_calendar without akudiko_list. To add an "
    "appointment call akudiko_calendar_add once; it adds nothing yet: ask the user exactly the returned question. The "
    "confirmation is handled without you. Appointments can neither be changed nor deleted; say so if asked."
)
TIME = "local date or time, YYYY-MM-DD or YYYY-MM-DDTHH:MM"
# The model gets the reason and tries once more; the request is not refused yet.
CORRECT_PERIOD = {"result": "invalid period", "correct": f"{TIME}; the start is before the end. Call the tool again."}
CORRECT_APPOINTMENT = {"result": "invalid day or time", "correct": "day as YYYY-MM-DD, time as HH:MM. Call the tool again."}
PAST_APPOINTMENT = {"result": "the day is in the past", "correct": "If the user named no year, call the tool again with the next such "
                    "day. Otherwise say that only coming appointments can be entered."}


class PeriodTool(AnswerTool):
    """Tool with a period, which the model may have to correct."""

    async def ask(self, pod, args):
        self.coordinator.verify_origin(pod)
        try:
            return await self.read(pod, args)
        except InvalidPeriod:
            return CORRECT_PERIOD

    async def read(self, pod: str, args: dict) -> dict:
        raise NotImplementedError


class HistoryTool(PeriodTool):
    name = "akudiko_history"
    description = (
        "Past values. Give exactly one subject: entity_id for an entity of akudiko_list, whereabouts true for where the user "
        "was (person only if the user named somebody), or health with the name of a health value of the user, for example "
        "Schlafdauer. Returns lowest, highest and mean value, the total of a counter, or how long every state lasted."
    )
    parameters = vol.Schema({
        vol.Required("start", description=TIME): str,
        vol.Optional("end", description=f"{TIME}; a date includes the whole day; now if omitted"): str,
        vol.Optional("entity_id"): str,
        vol.Optional("whereabouts", default=False): bool,
        vol.Optional("person"): str,
        vol.Optional("health"): str,
    })
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=False)

    async def read(self, pod, args):
        history, times = self.coordinator.management.history, (args["start"], args.get("end"))
        if args.get("whereabouts") or args.get("person"):
            return await history.of_person(pod, args.get("person"), *times)
        if health := args.get("health"):
            return await history.of_health(pod, health, *times)
        return await history.of_entity(pod, args["entity_id"], *times)


class CalendarTool(PeriodTool):
    name = "akudiko_calendar"
    description = ("Read appointments of the family. own is true only if the user asks for his own personal appointments. "
                   "search limits the result to titles that contain all its words.")
    parameters = vol.Schema({
        vol.Required("first_day", description="YYYY-MM-DD"): str,
        vol.Optional("last_day", description="YYYY-MM-DD; the same day if omitted"): str,
        vol.Optional("search"): str,
        vol.Optional("own", default=False): bool,
    })
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=False)

    async def read(self, pod, args):
        return await self.coordinator.management.calendar.read(
            pod, args["first_day"], args.get("last_day"), args.get("search"), args.get("own", False))


class CalendarAddTool(AnswerTool):
    name = "akudiko_calendar_add"
    description = ("Prepare one new appointment for the family calendar, only if the user explicitly asks for it. Omit time for "
                   "a whole day. If the user named no day, ask for it instead of calling this tool.")
    parameters = vol.Schema({
        vol.Required("title"): str,
        vol.Required("day", description="YYYY-MM-DD"): str,
        vol.Optional("time", description="HH:MM"): str,
        vol.Optional("minutes", description="duration, only if the user named one"): vol.Coerce(int),
        vol.Optional("place"): str,
    })
    annotations = llm.ToolAnnotations(read_only=False, destructive=False, idempotent=False, open_world=False)

    async def ask(self, pod, args):
        try:
            return {"say": await self.coordinator.management.calendar.propose(
                pod, args["title"], str(args["day"]), args.get("time"), args.get("minutes"), args.get("place"))}
        except PastDay:
            return PAST_APPOINTMENT
        except InvalidPeriod:
            return CORRECT_APPOINTMENT


def knowledge(coordinator) -> tuple[list, str]:
    """Tools and instructions for what is installed and released."""
    tools, text = [], ""
    if coordinator.management.history.available():
        tools.append(HistoryTool)
        text += PROMPT_HISTORY
        if Soma.key not in coordinator.management.dodena.available():
            text += " Health values are not available."
    if coordinator.management.calendar.configured():
        tools += [CalendarTool, CalendarAddTool]
        text += PROMPT_CALENDAR
    return tools, text
