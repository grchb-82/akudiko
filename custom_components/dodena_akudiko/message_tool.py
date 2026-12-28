"""Tool of the language model for messages to other persons."""
import probatio as vol
from homeassistant.helpers import llm

from .dodena_tools import AnswerTool

PROMPT_MESSAGES = (
    " For 'sag Anna', 'richte Anna aus' or 'frag Anna' call akudiko_tell once, without akudiko_list. It speaks to that person "
    "at once or as soon as possible; a certain time or condition is not possible, say so if asked."
)


class TellTool(AnswerTool):
    name = "akudiko_tell"
    description = (
        "Tell another person in the house something; the AKUDIKO next to that person speaks it. message is in the language of "
        "the user and speaks directly to the person, as the user would do it: 'sag Anna, dass ich später komme' becomes 'Ich "
        "komme später.', 'sag Anna, sie soll essen kommen' becomes 'Komm bitte essen.', 'frag Anna, ob sie Hunger hat' becomes "
        "'Hast du Hunger?'. Add nothing. If the user named no person or no message, ask for it instead of calling this tool."
    )
    parameters = vol.Schema({
        vol.Required("person", description="name or title as the user said it"): str,
        vol.Required("message"): str,
    })
    annotations = llm.ToolAnnotations(read_only=False, destructive=False, idempotent=False, open_world=False)

    async def ask(self, pod, args):
        messages, name = self.coordinator.management.messages, args["person"]
        person = messages.recipient(name) or messages.alike(name)
        return {"say": await messages.send(pod, person, args["message"]) if person else messages.unknown(name)}
