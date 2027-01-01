"""Open tasks of the children for the display: the to-do list that MATHEMARCH fills, and the open vocabulary.

Only titles and dates are read. Descriptions contain personal hints and stay unread.
"""
import logging
import re

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util

from .const import TASKS_NAME
from .dodena.learning import Vocabulary
from .location import clean
from .nina import printable
from .subjects import untaken

_LOGGER = logging.getLogger(__name__)
REFRESH = 60.0       # seconds between two requests to an unchanged list
MAX_CHILDREN = 5
MAX_TEXT = 250       # bytes; an ESPHome text accepts 255
MAX_SUBJECT, MAX_ACTIVITY = 20, 30
MAX_SPOKEN = 160     # letters
MAX_COLLECTION = 19  # letters of a collection that fit on the display
NO_LIST, NO_CARDS = "!Keine Aufgabenliste", "!Keine Vokabeldaten"
NOTHING = "0"
LEARNING, HOMEWORK, OVERDUE = "l", "h", "o"
NO_SUBJECT = "Aufgabe"
# Titles of MATHEMARCH, e.g. "Lernen: Mathematik – Wissen abrufen (25 min)"
STUDY = re.compile(r"Lernen: (?P<subject>.+?) – (?P<activity>.+?)(?: \((?P<minutes>\d{1,3}) min\))?")
# Homework of a school begins with the day on which it was set: "[2026-12-18] MATHEMATIK: S. 67"
LISTED = re.compile(r"\[[\d.-]{8,10}\]\s*")
OTHER = re.compile(r"(?:Hausaufgabe: )?(?P<subject>[^:–]{2,20}?)(?:: | – | - )(?P<activity>.+)")


def short_title(title: str) -> str:
    """Leave out words in the middle: "English G Access BaWü 3" differs from its neighbours only at the end."""
    words = title.split()
    while len(" ".join(words)) > MAX_COLLECTION and len(words) > 2:
        del words[len(words) // 2]
    return " ".join(words)


class LearningTasks:
    def __init__(self, management, platform: str):
        self.m = management
        self.c = management.c
        self.platform = platform
        self.read: dict[str, tuple[object, float, list | None]] = {}    # list -> version, time, items

    async def update(self, children: dict[str, Vocabulary]) -> None:
        """Write the tasks in the order in which the display knows the children."""
        names = list(children)
        lists = self.lists() if children else {}
        for number in range(1, MAX_CHILDREN + 1):
            text = ""
            if number <= len(children):
                name = names[number - 1]
                items = await self.items(lists.get(name))
                cards = children[name]
                text = self.text(items or [], cards)
                if text == NOTHING and (items is None or cards.complete is False):
                    text = NO_LIST if items is None else NO_CARDS
            for pod in self.c.options.get("pods", {}):
                if self.m.offers(pod, "text", TASKS_NAME.format(number)):
                    await self.m.sync_text(pod, TASKS_NAME.format(number), text)

    def lists(self) -> dict[str, str]:
        """Name of the child as shown by Home Assistant -> its to-do list."""
        return {name: profile.get("todo") for name, profile in self.profiles().items()}

    def profiles(self) -> dict[str, dict]:
        """Name of the child as shown by Home Assistant -> its settings in MATHEMARCH."""
        result, devices = {}, dr.async_get(self.c.hass)
        for entry in self.c.hass.config_entries.async_entries(self.platform):
            profiles = dict(entry.options or entry.data).get("children") or []
            known = {(self.platform, f"{entry.entry_id}_{profile.get('id')}"): profile for profile in profiles}
            for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
                if profile := next((known[i] for i in device.identifiers if i in known), None):
                    result[device.name_by_user or device.name or ""] = profile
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
            items = self.attended(entity_id, answer[entity_id]["items"])
        except (HomeAssistantError, KeyError, TypeError):
            _LOGGER.debug("To-do list of a child is not available")
            items = None
        self.read[entity_id] = state.last_updated, now, items
        return items

    def attended(self, entity_id: str, items: list) -> list:
        """Without homework of subjects that the child does not attend."""
        subjects = next((profile.get("untaken_subjects") for profile in self.profiles().values()
                         if profile.get("todo") == entity_id), None)
        if not subjects:
            return items
        titles = [self.title(item) if isinstance(item, dict) else "" for item in items]
        return [item for item, title in zip(items, titles) if not untaken(title.partition(":")[0], subjects)]

    @staticmethod
    def title(item: dict) -> str:
        title = str(item.get("summary") or "").strip()
        listed = LISTED.match(title)
        return title[listed.end():] or title if listed else title

    async def spoken(self, entity_id: str | None) -> list[str] | None:
        """Open tasks of one child in the order of the display, or None if its list cannot be read."""
        if (items := await self.items(entity_id)) is None:
            return None
        today = dt_util.now().date()
        result = []
        for _, (kind, minutes, subject, activity) in sorted(
                task for item in items if isinstance(item, dict) and (task := self.task(item, today, MAX_SPOKEN, MAX_SPOKEN))):
            name = activity if subject == NO_SUBJECT else f"{subject} {activity}"
            length = f" mit {minutes} Minuten" if minutes else ""
            result.append(f"{name}{length}{' (überfällig)' if kind == OVERDUE else ''}")
        return result

    @classmethod
    def task(cls, item: dict, today, subject_length: int = MAX_SUBJECT, activity_length: int = MAX_ACTIVITY) -> tuple | None:
        """Sort key and fields of an open task; study sessions of later days are not part of the plan.

        The display has room for a few letters only, a voice has not."""
        title = cls.title(item)
        due = dt_util.parse_date(str(item.get("due") or "")[:10])
        study = STUDY.fullmatch(title)
        if not title or study and due and due > today:
            return None
        overdue = due is not None and due < today
        found = study or OTHER.fullmatch(title)
        subject, activity = (found["subject"], found["activity"]) if found else (NO_SUBJECT, title)
        minutes = (study["minutes"] or "") if study else ""
        kind = OVERDUE if overdue else LEARNING if study else HOMEWORK
        # A homework keeps its mark by the missing minutes, also if it is overdue.
        return ((not overdue, not study, due or today, title),
                (kind, minutes, clean(subject, subject_length), clean(activity, activity_length)))

    @staticmethod
    def collection(position: int, title: str, cards: int, minutes: int, today) -> tuple:
        """Cards of one collection, shown after the study sessions and before the homework."""
        name = "1 Vokabel" if cards == 1 else f"{cards} Vokabeln"
        shown = clean(printable(short_title(title)), MAX_ACTIVITY)
        return (True, False, today, f"\uffff{position:02}"), (LEARNING, str(max(1, minutes)), name, shown)

    def text(self, items: list, cards: Vocabulary = Vocabulary()) -> str:
        """Format described in learning_tasks.h."""
        today = dt_util.now().date()
        tasks = sorted([*(task for item in items if isinstance(item, dict) and (task := self.task(item, today))),
                        *(self.collection(position, *row, today) for position, row in enumerate(cards.collections))])
        entries = [",".join(fields) for _, fields in tasks]
        total = len(entries)
        while len(";".join((str(total), *entries)).encode()) > MAX_TEXT:
            entries.pop()
        return ";".join((str(total), *entries))
