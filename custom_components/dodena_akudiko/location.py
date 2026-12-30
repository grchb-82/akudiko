"""Beacon locations for the pod display: deck, room and position on the map.

Accuracy follows from the anchors that receive a beacon. The deck needs one
anchor, a measured position needs three surveyed anchors on that deck. Locations
are sent only while a location view is open. They are handed to the ESPHome
entity directly: the contents of an action call would be kept in the history.
"""
import asyncio
from dataclasses import dataclass, replace
import logging
import math
import re

from .anchors import distance
from .building import MAIN, contains, largest, part_of, rectangles
from .const import (
    FAST_SCAN_NAME, LOCATION_PLAN_NAME, LOCATION_POSITION_NAME, LOCATION_TARGET_NAME, LOCATION_VIEW_NAME,
)
from .policy import Denied

_LOGGER = logging.getLogger(__name__)
DECKS = (-1, 0, 1, 2, 3)
VIEW = re.compile(r"([0-9])(?::([0-4]))?\Z")  # beacon and, if chosen, index of the deck
ROOM_CODE = re.compile(r"[A-ZÄÖÜß0-9 -]{1,8}\Z")
MAX_ROOMS = 40
MAX_TEXT = 250                # bytes; an ESPHome text accepts 255
MAX_RANGE = 25.0              # metres; weaker signals do not locate a beacon
ROOM_RANGE = 4.0              # metres; within this range the anchor's room is named
MARGIN = 1.0                  # metres around anchors outside the entered rooms
DECK_CHANGE = 3.0             # dB another deck must be stronger before switching
MIN_ERROR, MAX_ERROR = 1.0, 10.0
FAST_SCAN_REFRESH = 20.0      # seconds; the pod scans faster for 30 s
NONE, APPROXIMATE, MEASURED = 0, 1, 2


@dataclass(frozen=True)
class Anchor:
    id: str
    area: str
    code: str
    deck: int | None
    x: float | None
    y: float | None
    part: str = MAIN


@dataclass(frozen=True)
class House:
    """Common outline of all decks of one part of the building."""
    x: float
    y: float
    width: float
    depth: float

    def share(self, x: float, y: float) -> str:
        """Position as two pairs of digits, 00 to 99 of width and depth."""
        def digits(value, size):
            return f"{max(0, min(99, round(value / size * 99))):02d}"
        return digits(x - self.x, self.width) + digits(y - self.y, self.depth)

    def clamp(self, x: float, y: float) -> tuple[float, float]:
        return (max(self.x, min(self.x + self.width, x)), max(self.y, min(self.y + self.depth, y)))


@dataclass(frozen=True)
class Fix:
    kind: int = NONE
    x: float = 0.0
    y: float = 0.0
    error: float = 0.0


@dataclass(frozen=True)
class Place:
    """Everything known about the current location of one beacon."""
    deck: int | None
    area: str | None
    fix: Fix
    samples: dict
    levels: dict
    ranges: dict
    by_deck: dict
    unsure: bool = False   # room named although it cannot be relied on
    part: str = MAIN       # of the building; the display and the map only show the main house


def clean(text: str, length: int) -> str:
    """Remove the separators of the transfer format."""
    return re.sub(r"[|,;/!\s]+", " ", text).strip()[:length].strip()


def outline(anchors: list[Anchor], rooms: dict) -> House | None:
    xs, ys = [], []
    for shape in (shape for room in rooms.values() for shape in rectangles(room)):
        xs += (shape["x"], shape["x"] + shape["width"])
        ys += (shape["y"], shape["y"] + shape["depth"])
    # Without rooms the anchors define the outline.
    margin = 0.0 if rooms else MARGIN
    for anchor in anchors:
        if anchor.x is not None:
            xs += (anchor.x - margin, anchor.x + margin)
            ys += (anchor.y - margin, anchor.y + margin)
    if not xs or max(xs) - min(xs) < 1 or max(ys) - min(ys) < 1:
        return None
    return House(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))


def trilaterate(points: list[tuple[float, float, float]], house: House) -> Fix | None:
    """Weighted least squares for (x, y, range); near anchors count more."""
    weights = [1 / max(r, 0.5) ** 2 for _, _, r in points]
    total = sum(weights)
    x = sum(w * p[0] for w, p in zip(weights, points)) / total
    y = sum(w * p[1] for w, p in zip(weights, points)) / total
    # Anchors on one line cannot tell the two sides apart.
    sxx = sum((p[0] - x) ** 2 for p in points)
    syy = sum((p[1] - y) ** 2 for p in points)
    sxy = sum((p[0] - x) * (p[1] - y) for p in points)
    if sxx * syy - sxy ** 2 <= 0.02 * (sxx + syy) ** 2:
        return None
    for _ in range(20):
        a = b = c = u = v = 0.0
        for (px, py, r), w in zip(points, weights):
            reach = max(math.hypot(x - px, y - py), 0.05)
            dx, dy, miss = (x - px) / reach, (y - py) / reach, reach - r
            a, b, c = a + w * dx * dx, b + w * dx * dy, c + w * dy * dy
            u, v = u + w * dx * miss, v + w * dy * miss
        a, c = a + 0.05 * total, c + 0.05 * total  # damping
        determinant = a * c - b * b
        step_x, step_y = (c * u - b * v) / determinant, (a * v - b * u) / determinant
        x, y = house.clamp(x - step_x, y - step_y)
        if math.hypot(step_x, step_y) < 0.01:
            break
    misses = [math.hypot(x - px, y - py) - r for px, py, r in points]
    error = max(MIN_ERROR, math.sqrt(sum(w * m * m for w, m in zip(weights, misses)) / total))
    return Fix(MEASURED, x, y, error) if error <= MAX_ERROR else None


def room_at(rooms: dict, deck: int, x: float, y: float) -> str | None:
    return next((area for area, room in rooms.items() if room["deck"] == deck and contains(room, x, y)), None)


def within(part: str, anchors: list[Anchor], rooms: dict) -> tuple[list[Anchor], dict]:
    """Anchors and rooms of one part of the building."""
    return [anchor for anchor in anchors if anchor.part == part], {area: room for area, room in rooms.items() if part_of(room) == part}


class Location:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.lock = asyncio.Lock()
        self.again = False
        self.fast_scan_at = -math.inf
        self.sent: dict[str, str] = {}    # plan last accepted by a pod with an open view
        self.decks: dict[str, tuple[str, int]] = {}   # beacon -> part of the building and deck shown last
        self.chosen: dict[str, str] = {}  # person -> beacon shown last

    def clear(self):
        self.sent.clear()
        self.decks.clear()
        self.chosen.clear()

    async def release(self, pod):
        """Remove the location from a pod that is about to be removed."""
        if self.view(pod) is not None:
            await self._send(pod, LOCATION_POSITION_NAME, "")
            await self._send(pod, LOCATION_PLAN_NAME, "")
        self.sent.pop(pod, None)

    def view(self, pod) -> tuple[int, int | None] | None:
        """Number of the beacon and the chosen deck, or None while the view is closed."""
        match = VIEW.match(self.m.state(pod, "sensor", LOCATION_VIEW_NAME))
        return (int(match[1]), None if match[2] is None else DECKS[int(match[2])]) if match else None

    async def update(self):
        """Update all open views; calls during an update lead to one repetition."""
        self.again = True
        if self.lock.locked():
            return
        async with self.lock:
            while self.again and self.c.active:
                self.again = False
                await self._update()

    async def _update(self):
        pods = self.c.options.get("pods", {})
        views = {pod: self.view(pod) for pod in pods}
        for pod in pods:
            if views[pod] is None:
                self.sent.pop(pod, None)
        opened = {pod: view for pod, view in views.items() if view is not None}
        for pod in list(opened):
            if await self.explain(pod):
                del opened[pod]
        for pod, (index, chosen_deck) in opened.items():
            plan, position = self.texts(pod, index, chosen_deck)
            if self.sent.get(pod) != plan and await self._send(pod, LOCATION_PLAN_NAME, plan):
                self.sent[pod] = plan
            await self._send(pod, LOCATION_POSITION_NAME, position)
        now = self.m.anchors.clock()
        if any(pods[pod].get("show_location") for pod in opened) and now - self.fast_scan_at >= FAST_SCAN_REFRESH:
            self.fast_scan_at = now
            await asyncio.gather(*(self._press_fast_scan(anchor)
                                   for anchor in (*pods, *self.c.options.get("anchors", {}))))

    def obstacle(self, pod) -> str | None:
        """Why a pod cannot show any location, as a text for its display."""
        from .coordinator import pod_offers
        if pod not in self.c.options.get("pods", {}):
            return "Nicht eingetragen"
        try:
            self.c.verify_origin(pod)
        except Denied:
            return "Raum prüfen"
        # Firmware before 0.1.21 lacks this entity and cannot read the positions.
        return None if pod_offers(self.c.hass, pod, "number", LOCATION_TARGET_NAME) else "Bitte aktualisieren"

    async def explain(self, pod) -> bool:
        """Name the obstacle on the display instead of leaving the pod waiting."""
        message = self.obstacle(pod)
        if message is None:
            return False
        self.sent.pop(pod, None)
        # The text contains no location, so the pod needs no verified room.
        await self._send(pod, LOCATION_POSITION_NAME, f"!{message}", verified=False)
        return True

    def _entity(self, pod, domain, name, verified=True):
        """Entity object of a reachable pod or anchor; everything but a hint needs a verification."""
        from .coordinator import pod_entity
        if verified:
            self.c.verify_station(pod)
        entity_id = pod_entity(self.c.hass, pod, domain, name)
        component = self.c.hass.data.get(domain)
        entity = component.get_entity(entity_id) if entity_id and component else None
        if entity is None or not entity.available:
            raise Denied("pod endpoint unavailable")
        return entity

    async def _send(self, pod, name, value, verified=True) -> bool:
        try:
            async with asyncio.timeout(3):
                await self._entity(pod, "text", name, verified).async_set_value(value)
            return True
        except Exception:
            _LOGGER.debug("Pod location endpoint unavailable: %s", name)
            return False

    async def _press_fast_scan(self, pod):
        try:
            async with asyncio.timeout(3):
                await self._entity(pod, "button", FAST_SCAN_NAME).async_press()
        except Exception:
            _LOGGER.debug("Fast measurement unavailable")

    # ---- Contents --------------------------------------------------------------

    def area_name(self, area) -> str:
        from homeassistant.helpers import area_registry as ar
        entry = ar.async_get(self.c.hass).async_get_area(area)
        return entry.name if entry else ""

    def anchors(self) -> list[Anchor]:
        options = self.c.options
        sources = [*options.get("pods", {}).items(), *options.get("anchors", {}).items()]
        if options.get("pi_anchor"):
            sources.append(("ha-pi", options["pi_anchor"]))
        result = []
        for anchor, config in sources:
            x, y, _ = config.get("coordinates") or (None, None, None)
            code = clean(self.area_name(config.get("area")).upper(), 3)
            result.append(Anchor(anchor, config.get("area"), code, config.get("deck"), x, y, part_of(config)))
        return result

    def texts(self, pod, index: int, chosen_deck: int | None = None) -> tuple[str, str]:
        """Plan and position for one pod; both formats are described in location.h."""
        options = self.c.options
        beacons = self.released()
        if not options["pods"][pod].get("show_location"):
            return "", "!Nicht freigegeben"
        if not beacons:
            return "", "!Kein Beacon frei"
        anchors, rooms = self.anchors(), options.get("rooms", {})
        own, shown_rooms = within(MAIN, anchors, rooms)
        house = outline(own, shown_rooms)
        visible = self.visible(beacons)
        label = visible[beacons[index % len(beacons)]]
        shown_beacons = sorted(set(visible.values()))
        number = shown_beacons.index(label)
        following = beacons.index(shown_beacons[(number + 1) % len(shown_beacons)])
        place = self.locate_beacon(label, options["beacons"][label], anchors, rooms)
        last = None if place.levels else self.m.presence.last(label)
        if last:
            place = replace(place, deck=last.deck, area=last.area, unsure=last.unsure)
        position = self.position(self.m.presence.person_name(label) or label, place, anchors, house, last.at if last else None)
        shown = place.deck if chosen_deck is None else chosen_deck
        return self.plan(anchors, shown_rooms, house, shown), f"{position}|{number + 1}/{len(shown_beacons)}/{following}"

    def released(self) -> list[str]:
        """Beacons whose location may be shown; the position in the list is their number."""
        return sorted(label for label, config in self.c.options.get("beacons", {}).items()
                      if config.get("consent") and config.get("show_location"))

    def visible(self, beacons) -> dict[str, str]:
        """Beacon to be shown for every released beacon.

        A person appears only once, whatever the number of beacons; all of them refer to the shown one.
        """
        result = {}
        for person, group in self.m.movement.persons(beacons).items():
            result |= dict.fromkeys(group, self.counting(person, group))
        return result

    def counting(self, person: str, group: list[str]) -> str:
        """The beacon that has moved last. As long as none has, the one received best, until it falls silent."""
        beacons, chosen = self.m.movement.current(group), self.chosen.get(person)
        if chosen not in beacons or not self.m.anchors.fresh(chosen):
            chosen = max(beacons, key=self.reception)
        self.chosen[person] = chosen
        return chosen

    def reception(self, label: str) -> tuple[float, float]:
        """Present level at the best anchor, then the time of the last reception."""
        level = max((sample.rssi + sample.offset for sample in self.m.anchors.fresh(label)), default=-math.inf)
        return level, self.m.anchors.last.get(label, -math.inf)

    def nearest(self, pod) -> str | None:
        """Released beacon closest to a pod: presumably that of the speaker."""
        options = self.c.options
        if not options["pods"][pod].get("show_location"):
            raise Denied("location view not released")
        ranges = {}
        for label in self.m.movement.current(self.released()):
            config = options["beacons"][label]
            for sample in self.m.anchors.fresh(label):
                if sample.anchor == pod:
                    ranges[label] = distance(sample.rssi + sample.offset, config["reference"], config["exponent"])
        return min(ranges, key=ranges.get, default=None)

    def persons(self, pod) -> list[str]:
        """Names a pod may ask for: persons, or beacons without a person."""
        if not self.c.options["pods"][pod].get("show_location"):
            raise Denied("location view not released")
        return sorted({self.m.presence.person_name(label) or label for label in self.released()})

    def beacon_of(self, pod, name: str) -> str | None:
        """Released beacon of a person that counts, the same as on the display."""
        name, names = name.strip().casefold(), self.persons(pod)
        titled = {self.m.presence.person_name(label) or label for label in self.m.crew.by_title(name)}
        # The first name is sufficient while it is unambiguous.
        found = ([n for n in names if n in titled]
                 or [n for n in names if n.casefold() == name]
                 or [n for n in names if n.casefold().split()[:1] == [name]])
        if len(found) != 1:
            return None
        labels = [label for label in self.released() if (self.m.presence.person_name(label) or label) == found[0]]
        return max(self.visible(labels).values(), key=self.reception)

    def place(self, label) -> Place:
        """Current location of one beacon, independent of an open view."""
        options = self.c.options
        anchors, rooms = self.anchors(), options.get("rooms", {})
        return self.locate_beacon(label, options["beacons"][label], anchors, rooms)

    def plan(self, anchors, rooms, house, deck) -> str:
        if house is None:
            return ""
        def symbol(anchor, code):
            place = house.share(anchor.x, anchor.y) if anchor.x is not None and anchor.part == MAIN else "----"
            return f"{'-' if anchor.deck is None else DECKS.index(anchor.deck)}{place}{code}"
        def rectangle(shape, code):
            start, end = house.share(shape["x"], shape["y"]), house.share(shape["x"] + shape["width"], shape["y"] + shape["depth"])
            return f"{start}{int(end[:2]) - int(start[:2]):02d}{int(end[2:]) - int(start[2:]):02d}{code}"

        def whole(room):
            """The largest rectangle carries the name; "+" joins the others to it."""
            first = largest(room)
            return [rectangle(first, room["code"]), *(rectangle(shape, "+") for shape in rectangles(room) if shape is not first)]
        head = f"{min(9999, round(house.width * 10))},{min(9999, round(house.depth * 10))},"
        head += "" if deck is None else str(DECKS.index(deck))
        shown = [entry for room in rooms.values() if room["deck"] == deck for entry in whole(room)]
        symbols = [symbol(anchor, anchor.code) for anchor in anchors]
        # Shorten to the size of the text entity: first the codes, then rooms.
        if len(self._join(head, symbols, shown).encode()) > MAX_TEXT:
            symbols = [symbol(anchor, "") for anchor in anchors]
        while shown and len(self._join(head, symbols, shown).encode()) > MAX_TEXT:
            shown.pop()
        text = self._join(head, symbols, shown)
        return text if len(text.encode()) <= MAX_TEXT else ""

    @staticmethod
    def _join(head, symbols, rooms) -> str:
        return ";".join((head, ",".join(symbols), ",".join(rooms)))

    def locate_beacon(self, label, config, anchors, rooms) -> Place:
        # The summary mean reacts slowly; half of the latest scan follows a moving beacon.
        samples = {s.anchor: s for s in self.m.anchors.fresh(label)}
        levels = {a.id: (samples[a.id].mean + samples[a.id].rssi) / 2 + samples[a.id].offset
                  for a in anchors if a.id in samples}
        ranges = {anchor: distance(level, config["reference"], config["exponent"]) for anchor, level in levels.items()}
        heard: dict[tuple[str, int], float] = {}
        for anchor in anchors:
            if anchor.id in levels and anchor.deck is not None:
                heard[anchor.part, anchor.deck] = max(levels[anchor.id], heard.get((anchor.part, anchor.deck), -math.inf))
        part, deck = self.choose_deck(label, heard) or (MAIN, None)
        by_deck = {each: heard.get((part, each)) for each in DECKS}
        # Anchors of another building or wing would only disturb.
        own, rooms = within(part, anchors, rooms)
        house = outline(own, rooms)
        on_deck = [a for a in own if a.deck == deck and a.id in levels] if deck is not None else []
        fix = self.locate(on_deck, ranges, rooms, house, config) if on_deck and house else Fix()
        # Without any deck assignment the nearest anchor still names the room.
        nearest = max(on_deck or [a for a in anchors if a.id in levels], key=lambda a: levels[a.id], default=None)
        room = room_at(rooms, deck, fix.x, fix.y) if fix.kind == MEASURED else None
        # A distant anchor or an uncalibrated beacon still names a room, but marked.
        unsure = bool(nearest) and (not config.get("calibrated") or ranges[nearest.id] > ROOM_RANGE)
        if room is None and nearest:
            room = nearest.area
        return Place(deck, room, fix, samples, levels, ranges, by_deck, unsure and bool(room),
                     nearest.part if nearest else part)

    def position(self, name, place, anchors, house, last: float | None = None) -> str:
        """"last" is the time of the last reception if there is none at the moment."""
        now, levels, ranges, by_deck = self.m.anchors.clock(), place.levels, place.ranges, place.by_deck
        fix = place.fix if place.part == MAIN else Fix()
        at = house.share(fix.x, fix.y) if fix.kind else ""
        age = min(9999, max(0, round(now - max((place.samples[a].received for a in levels), default=now if last is None else last))))
        bars = "".join("0" if by_deck[d] is None else str(max(1, min(5, math.ceil((by_deck[d] + 100) / 12))))
                       for d in DECKS)
        room = clean(self.area_name(place.area), 14) if place.area else ""
        if room and place.unsure:
            room += "?"
        return "|".join((
            clean(name, 14), "" if place.deck is None else str(DECKS.index(place.deck)),
            room, str(fix.kind),
            str(int(at[:2])) if at else "", str(int(at[2:])) if at else "",
            str(round(fix.error * 10)) if fix.kind == MEASURED else "", str(age),
            f"{len(levels)}/{len(anchors)}", bars,
            ",".join(str(min(999, round(ranges[a.id] * 10))) if a.id in ranges else "-" for a in anchors)))

    def choose_deck(self, label, heard: dict[tuple[str, int], float]) -> tuple[str, int] | None:
        """Part of the building and deck with the strongest anchor; small differences do not switch them."""
        if not heard:
            self.decks.pop(label, None)
            return None
        best, last = max(heard, key=heard.get), self.decks.get(label)
        if last in heard and heard[best] - heard[last] < DECK_CHANGE:
            best = last
        self.decks[label] = best
        return best

    @staticmethod
    def locate(anchors, ranges, rooms, house, config) -> Fix:
        """Measured position, or an approximation from the nearest anchors."""
        placed = [(a.x, a.y, ranges[a.id]) for a in anchors if a.x is not None and ranges[a.id] <= MAX_RANGE]
        if len(placed) >= 3 and config.get("calibrated"):
            fix = trilaterate(placed, house)
            if fix:
                return fix
        if len(placed) >= 2:
            weights = [1 / max(r, 0.5) ** 2 for _, _, r in placed]
            return Fix(APPROXIMATE, sum(w * p[0] for w, p in zip(weights, placed)) / sum(weights),
                       sum(w * p[1] for w, p in zip(weights, placed)) / sum(weights))
        nearest = min(anchors, key=lambda a: ranges[a.id])
        room = rooms.get(nearest.area)
        if room and room["deck"] == nearest.deck:
            middle = largest(room)
            return Fix(APPROXIMATE, middle["x"] + middle["width"] / 2, middle["y"] + middle["depth"] / 2)
        if nearest.x is not None:
            return Fix(APPROXIMATE, nearest.x, nearest.y)
        return Fix()
