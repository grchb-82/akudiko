"""Questions about devices that cannot be reached, for example "Ist die Stehlampe erreichbar?".

The language model only gets what has a value, so it knows nothing about a device that is offline.
AKUDIKO therefore answers such questions itself, for released devices only.
"""
from __future__ import annotations

import re

from homeassistant.helpers import device_registry as dr, entity_registry as er

from .const import READ_DOMAINS
from .dodena.values import listing, plain
from .sentences import words

MOST = 6                             # names in one answer
LONGEST = 14                         # words of a question
UNREACHABLE = "unavailable"
OFFLINE = r"(?:nicht (?:mehr )?(?:erreichbar|verfügbar|online|verbunden)|offline|unerreichbar)"
ONLINE = r"(?:erreichbar|verfügbar|online|verbunden)"
SMALL = r"(?: (?:gerade|aktuell|momentan|denn|noch|wieder|überhaupt|eigentlich|alles|im haus|im ganzen haus))*"
# Kind of device in a question -> domains
KINDS = {r"geräte?|entitäten": READ_DOMAINS, r"lampen?|lichter|leuchten": frozenset({"light"}),
         r"steckdosen?|schalter": frozenset({"switch"}),
         r"thermostate?|heizungen": frozenset({"climate"}), r"rollos?|rollläden|jalousien": frozenset({"cover"}),
         r"sensoren|fühler": frozenset({"sensor", "binary_sensor"})}
KIND = "|".join(KINDS)
ALL = tuple(re.compile(pattern) for pattern in (
    rf"(?:welche|was für) (?P<kind>{KIND})(?P<before>.*?) (?:sind|ist){SMALL}(?P<place>.*?) {OFFLINE}",
    rf"(?:was|wer) ist{SMALL}(?P<place>.*?) {OFFLINE}",
    rf"(?:sind|ist){SMALL} (?:alle|alles)(?: (?P<kind>{KIND}))?{SMALL}(?P<place>.*?) {ONLINE}",
    rf"gibt es (?P<kind>{KIND})(?P<place>.*?) die{SMALL} {OFFLINE} sind"))
ONE = re.compile(rf"(?:ist|sind) (?P<name>.+?){SMALL}(?: nicht(?: mehr)?)?{SMALL} (?:{ONLINE}|offline|unerreichbar)")
SHOWN = {"on": "an", "off": "aus"}
SWITCHED = ("light", "switch", "fan", "input_boolean", "media_player")
HERE = re.compile(r"\bhier\b", re.IGNORECASE)


class Reachability:
    def __init__(self, management):
        self.m = management
        self.c = management.c

    def answer(self, pod: str, text: str) -> str | None:
        """None if the sentence is about something else, or about a name that nobody knows."""
        sentence = words(text)
        if len(sentence.split()) > LONGEST:
            return None
        if match := next((found for pattern in ALL if (found := pattern.fullmatch(sentence))), None):
            found = match.groupdict()
            return self.all(pod, text, found.get("kind"), f"{found.get('before') or ''} {found['place']}")
        match = ONE.fullmatch(sentence)
        return self.one(pod, match["name"]) if match else None

    def one(self, pod: str, name: str) -> str | None:
        found, _ = self.m.heard_names.meant(name, self.m.heard_names.released(pod))
        if not found:
            return None
        title, state = found[0].title, self.c.hass.states.get(found[0].entity_id)
        if state.state == UNREACHABLE:
            return f"{title} ist nicht erreichbar."
        shown = SHOWN.get(state.state) if state.domain in SWITCHED else None
        return f"{title} ist erreichbar{f' und {shown}' if shown else ''}."

    def all(self, pod: str, text: str, kind: str | None, place: str) -> str | None:
        """Names of all devices that are completely offline."""
        origin = self.c.verify_origin(pod)
        areas, rest = self.m.scope.without_rooms(place.strip())
        if re.sub(r"\b(?:im|in|der|dem|den)\b", "", rest).strip():
            return None                                          # a place that is no room, for example "im Auto"
        if HERE.search(text):
            areas.add(origin)
        domains = next((domains for names, domains in KINDS.items() if kind and re.fullmatch(names, kind)), READ_DOMAINS)
        names = self.offline(pod, domains, areas)
        if not names:
            return "Alles ist erreichbar."
        more = len(names) - MOST
        told = [*names[:MOST], *([f"{more} weitere"] if more > 0 else [])]
        return f"Nicht erreichbar {'ist' if len(names) == 1 else 'sind'}: {listing(told)}."

    def offline(self, pod: str, domains: frozenset[str], areas: set[str]) -> list[str]:
        devices: dict[str, list[tuple[bool, str]]] = {}          # device -> offline and name of each of its entities
        registry, conditions = dr.async_get(self.c.hass), self.m.personal_reminders.conditions
        for entity in er.async_get(self.c.hass).entities.values():
            state = self.c.hass.states.get(entity.entity_id)
            # A value that Home Assistant calculates belongs to no device.
            if (state is None or entity.disabled_by or entity.domain not in domains
                    or not entity.device_id and entity.domain in ("sensor", "binary_sensor")
                    or areas and self.c.clear_area(entity.entity_id) not in areas or not conditions.readable_at(pod, entity.entity_id)):
                continue
            devices.setdefault(entity.device_id or entity.entity_id, []).append((state.state == UNREACHABLE, plain(state.name)))
        found = []
        for key, entities in devices.items():
            if all(offline for offline, _ in entities):
                device = registry.async_get(key) if "." not in key else None
                found.append(entities[0][1] if device is None or len(entities) == 1 else
                             plain(device.name_by_user or device.name or entities[0][1]))
        return sorted(set(found), key=str.casefold)
