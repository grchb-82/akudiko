"""Open tasks of the children for the display, read from the to-do list that MATHEMARCH fills.

Only titles and dates are read. Descriptions contain personal hints and stay unread.
"""
import logging
import re

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util

from .const import TASKS_NAME
from .location import clean

_LOGGER = logging.getLogger(__name__)
REFRESH = 60.0       # seconds between two requests to an unchanged list
MAX_CHILDREN = 5
MAX_TEXT = 250       # bytes; an ESPHome text accepts 255
MAX_SUBJECT, MAX_ACTIVITY = 20, 30
NO_LIST = "!Keine Aufgabenliste"
LEARNING, HOMEWORK, OVERDUE = "l", "h", "o"
# Titles of MATHEMARCH, e.g. "Lernen: Mathematik – Wissen abrufen (25 min)"
STUDY = re.compile(r"Lernen: (?P<subject>.+?) – (?P<activity>.+?)(?: \((?P<minutes>\d{1,3}) min\))?")
OTHER = re.compile(r"(?:Hausaufgabe: )?(?P<subject>[^:–]{2,20}?)(?:: | – | - )(?P<activity>.+)")


class LearningTasks:
    def __init__(self, management, platform: str):
        self.m = management
        self.c = management.c
        self.platform = platform
        self.read: dict[str, tuple[object, float, list | None]] = {}    # list -> version, time, items

    async def update(self, children: list[str]) -> None:
        """Write the tasks in the order in which the display knows the children."""
        lists = self.lists() if children else {}
        for number in range(1, MAX_CHILDREN + 1):
            text = ""
            if number <= len(children):
                items = await self.items(lists.get(children[number - 1]))
                text = NO_LIST if items is None else self.text(items)
            for pod in self.c.options.get("pods", {}):
                if self.m.offers(pod, "text", TASKS_NAME.format(number)):
                    await self.m.sync_text(pod, TASKS_NAME.format(number), text)

    def lists(self) -> dict[str, str]:
        """Name of the child as shown by Home Assistant -> its to-do list."""
        result, devices = {}, dr.async_get(self.c.hass)
        for entry in self.c.hass.config_entries.async_entries(self.platform):
            profiles = dict(entry.options or entry.data).get("children") or []
            known = {(self.platform, f"{entry.entry_id}_{profile.get('id')}"): profile for profile in profiles}
            for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
                if profile := next((known[i] for i in device.identifiers if i in known), None):
                    result[device.name_by_user or device.name or ""] = profile.get("todo")
        return result

    async def items(self, entity_id: str | None) -> list | None:
        state = self.c.hass.states.get(entity_id) if entity_id else None
        if state is None or state.state in ("unavailable", "unknown"):
            return None
        now = self.m.anchors.clock()
        version, at, items = self.read.get(entity_id, (None, 0.0, None))
        if version == state.last_updated and now - at < REFRESH:
            return items
        try:
            answer = await self.c.hass.services.async_call(
                "todo", "get_items", {"entity_id": entity_id, "status": ["needs_action"]},
                blocking=True, return_response=True)
            items = answer[entity_id]["items"]
        except (HomeAssistantError, KeyError, TypeError):
            _LOGGER.debug("To-do list of a child is not available")
            items = None
        self.read[entity_id] = state.last_updated, now, items
        return items

    @staticmethod
    def task(item: dict, today) -> tuple | None:
        """Sort key and fields of an open task; study sessions of later days are not part of the plan."""
        title = str(item.get("summary") or "").strip()
        due = dt_util.parse_date(str(item.get("due") or "")[:10])
        study = STUDY.fullmatch(title)
        if not title or study and due and due > today:
            return None
        overdue = due is not None and due < today
        found = study or OTHER.fullmatch(title)
        subject, activity = (found["subject"], found["activity"]) if found else ("Aufgabe", title)
        minutes = (study["minutes"] or "") if study else ""
        kind = OVERDUE if overdue else LEARNING if study else HOMEWORK
        # A homework keeps its mark by the missing minutes, also if it is overdue.
        return ((not overdue, not study, due or today, title),
                (kind, minutes, clean(subject, MAX_SUBJECT), clean(activity, MAX_ACTIVITY)))

    def text(self, items: list) -> str:
        """Format described in learning_tasks.h."""
        today = dt_util.now().date()
        tasks = sorted(task for item in items if isinstance(item, dict) and (task := self.task(item, today)))
        entries = [",".join(fields) for _, fields in tasks]
        total = len(entries)
        while len(";".join((str(total), *entries)).encode()) > MAX_TEXT:
            entries.pop()
        return ";".join((str(total), *entries))
