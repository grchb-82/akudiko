"""Room in which a beacon stays, as a basis for the device trackers.

A single scan can miss a beacon or favour a neighbouring room. A new room is
therefore taken over only after it has been confirmed for a while. A beacon that falls silent,
like many locked iPhones, keeps its last room as long as nothing says that its owner has left.
"""
from dataclasses import dataclass

from .const import DOMAIN

SETTLE = 30.0    # seconds a new room must persist; two regular scans
AWAY = 180.0     # seconds without reception until the beacon counts as absent
KEPT = 86400.0   # seconds the last place of a silent beacon is told
TRACKER = "device_tracker"


@dataclass
class Stay:
    """Present is None until the first reliable statement."""
    received: float
    present: bool | None = None
    area: str | None = None
    deck: int | None = None
    candidate: str | None = None
    since: float = 0.0
    unsure: bool = False
    doubted: float | None = None   # since when the certainty differs


@dataclass(frozen=True)
class Seen:
    """Last place at which a beacon was received."""
    at: float
    area: str | None
    deck: int | None
    unsure: bool


def tracked(options: dict) -> list[str]:
    """Beacons for which the administrator has requested a device tracker."""
    return sorted(label for label, config in options.get("beacons", {}).items()
                  if config.get("consent") and config.get("tracker"))


def tracker_id(label: str) -> str:
    return f"beacon_{label}"


class Presence:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.stays: dict[str, Stay] = {}
        self.seen: dict[str, Seen] = {}
        self.listeners = []          # callbacks of the device trackers

    def update(self):
        """Evaluate the current samples and inform the device trackers."""
        labels = tracked(self.c.options)
        now = self.m.anchors.clock()
        # Other option changes keep the known rooms.
        self.stays = {label: stay for label, stay in self.stays.items() if label in labels}
        places = {label: self.m.location.place(label) for label, config in self.c.options.get("beacons", {}).items()
                  if config.get("consent")}
        self.seen = {label: seen for label, seen in self.seen.items() if label in places}
        for label, place in places.items():
            if place.levels:
                self.seen[label] = Seen(now, place.area, place.deck, place.unsure)
        for label in labels:
            place = places[label]
            self.observe(label, place.area, place.deck, bool(place.levels), now, place.unsure)
        for listener in self.listeners:
            listener()

    def observe(self, label, area, deck, heard, now, unsure=False):
        stay = self.stays.setdefault(label, Stay(received=now))
        if not heard:
            if now - stay.received >= AWAY and not (stay.present and self.m.movement.counts(label) and self.at_home(label)):
                self.stays[label] = Stay(received=stay.received, present=False)
            return
        stay.received = now
        known = stay.area
        if not stay.present:
            stay.present, stay.area, stay.candidate, stay.unsure = True, area, area, unsure
        elif area == stay.area:
            stay.candidate = area
        elif area != stay.candidate:
            stay.candidate, stay.since = area, now
        elif now - stay.since >= SETTLE:
            stay.area = area
        if stay.candidate == stay.area:
            stay.deck = deck
        self.certainty(stay, area, unsure, now, moved=stay.area != known)

    @staticmethod
    def certainty(stay, area, unsure, now, moved):
        """A new room brings its certainty; otherwise a change has to persist, too."""
        if moved:
            stay.unsure, stay.doubted = unsure, None
        elif area != stay.area or unsure == stay.unsure:
            stay.doubted = None
        elif stay.doubted is None:
            stay.doubted = now
        elif now - stay.doubted >= SETTLE:
            stay.unsure, stay.doubted = unsure, None

    def person(self, label) -> str | None:
        """Person to whom an iPhone or the device tracker of a beacon belongs."""
        from homeassistant.components.person import persons_with_entity
        from homeassistant.helpers import entity_registry as er
        owner = self.c.options.get("beacons", {}).get(label, {}).get("person")
        if owner and self.c.hass.states.get(owner):
            return owner
        entity_id = er.async_get(self.c.hass).async_get_entity_id(TRACKER, DOMAIN, tracker_id(label))
        for person in sorted(persons_with_entity(self.c.hass, entity_id)) if entity_id else ():
            if self.c.hass.states.get(person):
                return person
        return None

    def at_home(self, label) -> bool | None:
        """What the other trackers of the person say, e.g. the app on the phone; None if they say nothing."""
        from homeassistant.components.person import entities_in_person
        from homeassistant.helpers import entity_registry as er
        person, registry = self.person(label), er.async_get(self.c.hass)
        others = [state for entity_id in (entities_in_person(self.c.hass, person) if person else ())
                  if not ((entity := registry.async_get(entity_id)) and entity.platform == DOMAIN)
                  and (state := self.c.hass.states.get(entity_id)) and state.state not in ("unknown", "unavailable")]
        # A locked phone leaves the Wi-Fi now and then, its position is more reliable.
        others = [state for state in others if state.attributes.get("source_type") == "gps"] or others
        return any(state.state == "home" for state in others) if others else None

    def last(self, label) -> Seen | None:
        """Last place of a beacon that is not received, unless its owner has left the house."""
        seen = self.seen.get(label)
        if seen is None or self.m.anchors.clock() - seen.at > KEPT or self.at_home(label) is False:
            return None
        return seen

    def whereabouts(self, label) -> str | None:
        """Home, a zone or away according to the person; None if unknown."""
        person = self.person(label)
        state = self.c.hass.states.get(person).state if person else "unknown"
        if state in {"unknown", "unavailable"}:
            return None
        if state == "not_home":
            return "unterwegs"
        zones = {zone.name for zone in self.c.hass.states.async_all("zone") if zone.entity_id != "zone.home"}
        # Every other state is a room of the house, taken over from a beacon.
        return state if state in zones else "zuhause"

    def person_name(self, label) -> str | None:
        person = self.person(label)
        return self.c.hass.states.get(person).name if person else None
