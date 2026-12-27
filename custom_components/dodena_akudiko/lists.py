"""Shopping list and other to-do lists by voice."""
from __future__ import annotations

from homeassistant.core import Context

from .dodena.values import listing, plain
from .places import most_alike, plain as simple
from .policy import Denied
from .refusal import Refusal

ADD, REMOVE, CHANGE = 1, 2, 4      # features of a list
MOST = 60
NO_LIST = Refusal("In AKUDIKO ist keine Liste freigegeben.", "KEINE LISTE")


class Lists:
    def __init__(self, management):
        self.c = management.c

    def available(self, pod: str) -> dict[str, str]:
        """Released lists by their name in lower case."""
        found = {}
        for state in self.c.hass.states.async_all("todo"):
            try:
                self.c.require(pod, state.entity_id, write=False)
            except Denied:
                continue
            found[simple(state.name)] = state.entity_id
        return found

    def choose(self, pod: str, name: str | None) -> tuple[str | None, str]:
        """List that is meant, or a sentence."""
        lists = self.available(pod)
        if not lists:
            return None, NO_LIST
        wanted = simple(name or "")
        found = [entity_id for known, entity_id in lists.items() if wanted and (wanted in known or known in wanted)]
        if not found and wanted and (alike := most_alike(wanted, lists)):
            found = [lists[alike]]
        if not found and len(lists) == 1:
            found = list(lists.values())
        if len(found) == 1:
            return found[0], ""
        names = [plain(self.c.hass.states.get(entity_id).name) for entity_id in found or lists.values()]
        return None, f"Welche Liste meinst du: {listing(names, 'oder')}?"

    async def items(self, entity_id: str, context: Context | None) -> list[str]:
        answer = await self.c.hass.services.async_call(
            "todo", "get_items", {"entity_id": entity_id, "status": ["needs_action"]}, blocking=True, return_response=True, context=context)
        return [str(item.get("summary") or "") for item in (answer or {}).get(entity_id, {}).get("items", [])]

    async def read(self, pod: str, name: str | None, context: Context | None = None) -> dict:
        entity_id, problem = self.choose(pod, name)
        if entity_id is None:
            return {"say": problem}
        return {"list": plain(self.c.hass.states.get(entity_id).name),
                "open": [plain(item) for item in await self.items(entity_id, context)][:MOST]}

    async def change(self, pod: str, operation: str, item: str, name: str | None, context: Context | None = None) -> str | None:
        """None if it is done, otherwise a sentence."""
        entity_id, problem = self.choose(pod, name)
        if entity_id is None:
            return problem
        state, item = self.c.require(pod, entity_id, write=True), plain(item, 120)
        feature = {"add": ADD, "complete": CHANGE, "remove": REMOVE}[operation]
        if not item:
            raise Denied("value missing")
        if not int(state.attributes.get("supported_features") or 0) & feature:
            raise Denied("not offered")
        present = {simple(known): known for known in await self.items(entity_id, context)}
        known = present.get(simple(item)) or present.get(most_alike(simple(item), present) or "")
        if operation == "add":
            if simple(item) in present:
                return f"{item} steht schon auf der Liste."
            service, data = "add_item", {"item": item[:1].upper() + item[1:]}
        elif known is None:
            return f"{item} steht nicht auf der Liste."
        elif operation == "complete":
            service, data = "update_item", {"item": known, "status": "completed"}
        else:
            service, data = "remove_item", {"item": [known]}
        await self.c.hass.services.async_call("todo", service, {"entity_id": entity_id, **data}, blocking=True, context=context)
        return None
