"""Radio: stations of the Radio Browser integration, played by the player "Radio" of a device, or by another
player that is chosen for it in the options, see output.py.

The options name search terms, for example "SWR"; the stations that contain one of them are offered
on every device. Its display shows the chosen one and sends its keys; everything else is done here.
"""
from __future__ import annotations

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass
import logging
import re

from homeassistant.const import ENTITY_MATCH_ALL
from homeassistant.core import Event, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.target import TargetSelection, async_extract_referenced_entity_ids

from .const import CONFIRMED, RADIO_CHOICE_NAME, RADIO_NAME, RADIO_OPTION, RADIO_OUTPUT_NAME, RADIO_PLAYER, RADIO_TERMS_NAME
from .dodena.values import plain
from .location import clean
from .output import PLAYING
from .policy import Denied, roommates
from .radio_courtesy import Courtesy
from .radio_relay import close, needs_relay, relay
from .radio_sentences import RadioOrder, key, meant, radio_order
from .refusal import Refusal

_LOGGER = logging.getLogger(__name__)
BROWSER = "radio_browser"
SOURCE = f"media-source://{BROWSER}/"
LOCAL, COUNTRY = "local", "country"
DEFAULTS = {"terms": "SWR", "exclude": "", "source": LOCAL}
MOST, NAMED = 60, 8                         # stations on a device, and in a spoken answer
NAME_LENGTH, TERM_LENGTH = 40, 16           # characters on the display
FRESH, RETRY = 24 * 3600.0, 300.0           # seconds until the list is loaded again, also after an error
SEARCH_TIMEOUT, PLAY_TIMEOUT = 30, 15
PATIENCE = 5                                # seconds a question waits for a search
SETTLED = 0.7                               # seconds after the last key until a station is started
STEP = 0.1
RESTARTS, SPAN = 5, 600.0                   # how often a station that breaks off is started again, and within which time
PAUSE = 1.0                                 # seconds before that
LOST = 30.0                                 # seconds without sound until a station counts as switched off
GIVEN_UP = 15.0                             # seconds in which the display names a player that could not play a station
SOUNDING = PLAYING | {"on"}                 # some receivers never tell that they play
ALL = "ALLE SENDER"
MISSING, DISTURBED, OTHER = "RADIO BROWSER FEHLT", "KEINE VERBINDUNG", "ANDERE QUELLE"
NOTHING = Refusal("Ich habe keine Radiosender gefunden.", "KEINE SENDER")
STEPS = {"next": 1, "previous": -1}
LEVEL_KEPT = Refusal("Das Radio läuft, aber die Lautstärke ließ sich nicht einstellen.", "LAUTSTÄRKE BLEIBT")
UNREACHABLE = Refusal("Der Sender ist gerade nicht erreichbar.", "NICHT ERREICHBAR")


@dataclass(frozen=True)
class Station:
    id: str                                 # for the service that plays it
    name: str


def split(terms: str) -> list[str]:
    """Search terms as they were entered, without empty and repeated ones."""
    found: dict[str, str] = {}
    for term in terms.split(","):
        if key(term):
            found.setdefault(key(term), " ".join(term.split()))
    return list(found.values())


def matching(stations: Iterable[Station], terms: list[str], exclude: Iterable[str] = ()) -> list[Station]:
    """Stations with one of the terms in their names; case, spaces and signs do not matter."""
    wanted, unwanted, found = [key(term) for term in terms], [key(term) for term in exclude], {}
    for station in stations:
        name = key(station.name)
        if any(term in name for term in wanted) and not any(term in name for term in unwanted):
            found.setdefault(name, station)
    order = [([int(part) if part.isdigit() else 0 for part in re.findall(r"\d+", name)], name) for name in found]
    return [found[name] for _, name in sorted(order, key=lambda pair: (re.sub(r"\d+.*", "", pair[1]), pair[0], pair[1]))]


async def search(hass, source: str) -> list[Station]:
    """All stations near Home Assistant, or of its country."""
    from homeassistant.components import media_source
    if not hass.config.country:
        raise HomeAssistantError("no country in the settings of Home Assistant")
    path = LOCAL if source == LOCAL else f"{COUNTRY}/{hass.config.country}"
    async with asyncio.timeout(SEARCH_TIMEOUT):
        found = await media_source.async_browse_media(hass, SOURCE + path)
    return [Station(item.media_content_id, name) for item in found.children or ()
            if item.can_play and (name := clean(plain(item.title), NAME_LENGTH))]


class Radio:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.clock = management.anchors.clock
        self.stations: list[Station] | None = None      # those of the options
        self.problem = ""                               # shown instead of a station
        self.tried = float("-inf")
        self.loading: asyncio.Task | None = None
        self.on: dict[str, str] = {}                    # device -> station that shall be heard, empty for something else
        self.chosen: dict[str, Station] = {}
        self.elsewhere: dict[str, str] = {}             # device -> other player on which its radio has been started
        self.tasks: dict[str, asyncio.Task] = {}
        self.restarts: dict[str, list[float]] = {}
        self.silent: dict[str, float] = {}              # device -> since when nothing is heard although it shall be on
        self.begun: set[str] = set()                    # devices whose radio has been heard
        self.sent: dict[str, str] = {}                  # device -> what the other player has got for its station
        self.refused: dict[str, tuple[str, float]] = {} # device -> other player that could not play it, and when
        self.courtesy = Courtesy(self)

    def clear(self) -> None:
        for task in (self.loading, *self.tasks.values()):
            if task:
                task.cancel()
        self.tasks.clear()
        self.courtesy.clear()
        self.loading, self.stations, self.problem, self.tried = None, None, "", float("-inf")

    # Stations

    @property
    def options(self) -> dict:
        return DEFAULTS | self.c.options.get(RADIO_OPTION, {})

    @property
    def terms(self) -> list[str]:
        return split(self.options["terms"])

    async def load(self) -> None:
        self.tried, options = self.clock(), self.options
        try:
            found = await search(self.c.hass, options["source"])
        except (HomeAssistantError, TimeoutError) as err:
            installed = self.c.hass.config_entries.async_entries(BROWSER)
            self.problem = DISTURBED if installed else MISSING
            _LOGGER.log(logging.WARNING if installed else logging.DEBUG, "The radio stations could not be loaded: %s", err or type(err).__name__)
            return
        self.stations, self.problem = matching(found, self.terms, split(options["exclude"]))[:MOST], ""

    def begin(self) -> asyncio.Task:
        """Search in the background, because it takes some seconds; only one search at a time."""
        if self.loading is None or self.loading.done():
            self.loading = self.c.hass.async_create_task(self.refresh())
        return self.loading

    async def ready(self) -> None:
        """Right after the start or a change of the options the stations are still being searched."""
        if self.stations is None and not self.problem:
            await asyncio.wait([self.begin()], timeout=PATIENCE)

    def due(self) -> bool:
        age = self.clock() - self.tried
        return age >= FRESH or age >= RETRY and (self.stations is None or bool(self.problem))

    def term(self, pod: str) -> str:
        """Term that was chosen at the device; empty means all."""
        wanted = key(self.m.state(pod, "text", RADIO_CHOICE_NAME))
        return next((term for term in self.terms if key(clean(term, TERM_LENGTH)) == wanted), "") if len(self.terms) > 1 else ""

    def of(self, pod: str) -> list[Station]:
        term = self.term(pod)
        return matching(self.stations or (), [term]) if term else self.stations or []

    def current(self, pod: str) -> Station | None:
        """The chosen station; after a restart the device still knows its name."""
        stations = self.of(pod)
        if (station := self.chosen.get(pod)) in stations:
            return station
        name = key(self.m.state(pod, "text", RADIO_NAME).rpartition("|")[2])
        return next((station for station in stations if key(station.name) == name), stations[0] if stations else None)

    # Display

    def offered(self, pod: str) -> bool:
        return self.m.offers(pod, "text", RADIO_NAME) and self.m.offers(pod, "media_player", RADIO_PLAYER)

    def pods(self) -> list[str]:
        return [pod for pod in self.c.options.get("pods", {}) if self.offered(pod)]

    def text(self, pod: str) -> str:
        """"place|count|filter|name", see radio.h of the firmware."""
        terms = self.terms
        shown = clean(self.term(pod) or (terms[0] if len(terms) == 1 else ALL), TERM_LENGTH)
        if self.on.get(pod) == "":
            return f"0|0|{shown}|{OTHER}"
        if not (station := self.current(pod)):
            return f"0|0|{shown}|{self.problem}"
        stations = self.of(pod)
        return f"{stations.index(station) + 1}|{len(stations)}|{shown}|{station.name}"

    def output(self, pod: str) -> str:
        """"state|volume|name" of the other player, see radio.h of the firmware: 0 is off, 1 begins, 2 plays.

        3 means that it could not play the station, so that the device does it itself.
        """
        name, since = self.refused.get(pod, ("", 0.0))
        if name and self.clock() - since < GIVEN_UP:
            return f"3|0|{name}"
        player = self.other(pod)
        if not (state := self.c.hass.states.get(player or "")):
            return ""
        volume = round((self.level(pod) or 0) * 100)
        return f"{0 if pod not in self.on else 2 if state.state in ('playing', 'on') else 1}|{volume}|{self.title(player)}"

    def title(self, player: str) -> str:
        return clean(plain(state.name if (state := self.c.hass.states.get(player)) else player), NAME_LENGTH)

    def level(self, pod: str) -> float | None:
        """Volume of the radio; it does not change by becoming quieter for a dialogue."""
        lowered = self.courtesy.lowered.get(pod)
        return lowered.before if lowered else self.courtesy.level(self.player(pod))

    async def show(self, pod: str) -> None:
        if self.m.offers(pod, "text", RADIO_OUTPUT_NAME):
            await self.m.sync_text(pod, RADIO_OUTPUT_NAME, self.output(pod))
        if self.stations is not None or self.problem:
            await self.m.sync_text(pod, RADIO_NAME, self.text(pod))

    async def update(self) -> None:
        pods = self.pods()
        if pods and self.due():
            self.begin()
        for pod in pods:
            if pod not in self.on or self.playing(pod):
                self.silent.pop(pod, None)
                if pod in self.on:
                    self.begun.add(pod)
            elif self.clock() - self.silent.setdefault(pod, self.clock()) >= LOST:
                await self.lost(pod)
            if pod in self.elsewhere and self.alarmed(pod):
                await self.silence(pod)                 # an alarm ends the radio, as on the device itself
            await self.m.sync_text(pod, RADIO_TERMS_NAME, ",".join(clean(term, TERM_LENGTH) for term in self.terms)[:255])
            await self.show(pod)

    async def refresh(self) -> None:
        await self.load()
        for pod in self.pods():
            await self.show(pod)

    # Playing

    def own(self, pod: str) -> str | None:
        """Player "Radio" of the device."""
        from .coordinator import pod_entity
        return pod_entity(self.c.hass, pod, "media_player", RADIO_PLAYER)

    def other(self, pod: str) -> str | None:
        """Player that is used instead; one that has begun stays until the radio is switched off."""
        return self.elsewhere.get(pod) or (None if pod in self.on else self.m.output.player(pod))

    def player(self, pod: str) -> str | None:
        return self.other(pod) or self.own(pod)

    def playing(self, pod: str) -> bool:
        if other := self.elsewhere.get(pod):
            state = self.c.hass.states.get(other)
            return state is not None and state.state in SOUNDING
        return self.m.state(pod, "media_player", RADIO_PLAYER) == "playing"

    def alarmed(self, pod: str) -> bool:
        """An alarm clock rings, or there is a house alert. A device that is offline tells neither."""
        from .management import ALARM_STATUS, ALERT
        return (self.m.state(pod, "sensor", ALARM_STATUS) in ("Ringing", "Remote")
                or self.m.state(pod, "select", ALERT) in ("Gelb", "Rot"))

    async def call(self, player: str, service: str, **data) -> None:
        try:
            async with asyncio.timeout(PLAY_TIMEOUT):
                await self.c.hass.services.async_call("media_player", service, {"entity_id": player, **data}, blocking=True)
        except NotImplementedError as err:              # some receivers only claim to play a station
            raise HomeAssistantError(f"{player} cannot do this") from err

    async def play(self, pod: str, station: Station) -> None:
        """Start a station; the errors are left to the caller."""
        self.c.verify_origin(pod)
        # What plays on the device itself goes on there.
        if other := self.elsewhere.get(pod) or (None if self.playing(pod) else self.m.output.player(pod)):
            self.elsewhere[pod] = other
        player = other or self.own(pod)
        if not player or not other and self.m.state(pod, "media_player", RADIO_PLAYER) == "unavailable":
            raise Denied("unavailable")
        self.chosen[pod], self.on[pod] = station, station.id
        await self.show(pod)
        try:
            if other:
                await self.play_elsewhere(pod, other, station)
            else:
                await self.call(player, "play_media", media_content_id=station.id, media_content_type="music")
        except (HomeAssistantError, TimeoutError) as err:
            if self.on.get(pod) != station.id:
                raise
            if other and self.m.state(pod, "media_player", RADIO_PLAYER) != "unavailable":
                _LOGGER.warning("%s could not play the radio, AKUDIKO does it itself: %s", other, err or type(err).__name__)
                return await self.play_instead(pod, other, station, isinstance(err, TimeoutError))
            del self.on[pod]
            self.elsewhere.pop(pod, None)
            raise

    async def play_elsewhere(self, pod: str, player: str, station: Station) -> None:
        """Some players need Home Assistant to pass the station on, and others are asked first, see radio_relay.py."""
        self.begun.discard(pod)
        if not needs_relay(self.c.hass, player):
            self.sent[pod] = station.id
            try:
                return await self.call(player, "play_media", media_content_id=station.id, media_content_type="music")
            except HomeAssistantError as err:
                _LOGGER.debug("%s does not take the station itself: %s", player, err)
        self.sent[pod] = await relay(self.c.hass).open(pod, station.id, player)
        await self.call(player, "play_media", media_content_id=self.sent[pod], media_content_type="music",
                        extra={"title": station.name})

    async def play_instead(self, pod: str, other: str, station: Station, late: bool) -> None:
        """The other player has failed: the device plays the station itself, and its display says why."""
        self.forget(pod)
        if late:
            try:
                await self.call(other, "media_stop")
            except (HomeAssistantError, TimeoutError):
                _LOGGER.debug("The other player could not be stopped")
        self.on[pod], self.refused[pod] = station.id, (self.title(other), self.clock())
        await self.show(pod)
        try:
            await self.call(self.own(pod), "play_media", media_content_id=station.id, media_content_type="music")
        except (HomeAssistantError, TimeoutError):
            self.forget(pod)
            self.refused.pop(pod, None)                 # it was not because of the player
            raise

    async def lost(self, pod: str) -> None:
        """Nothing is heard: the device was restarted, for example, or the other player has never begun."""
        other, station = self.elsewhere.get(pod), self.chosen.get(pod)
        if not other or pod in self.begun or station is None or self.m.state(pod, "media_player", RADIO_PLAYER) == "unavailable":
            return self.forget(pod)
        _LOGGER.warning("%s took the radio station but does not play it, AKUDIKO does it itself", other)
        try:
            await self.play_instead(pod, other, station, late=True)
        except (HomeAssistantError, TimeoutError) as err:
            _LOGGER.warning("A radio station could not be played: %s", err or type(err).__name__)

    async def stop(self, pod: str) -> None:
        other = self.elsewhere.get(pod)
        self.forget(pod)
        if other:
            await self.call(other, "media_stop")
            await self.show(pod)
        else:
            await self.m.set_pod_entity(pod, "media_player", RADIO_PLAYER, "media_stop")

    async def silence(self, pod: str) -> None:
        """Stop without anybody waiting for it."""
        try:
            await self.stop(pod)
        except (Denied, HomeAssistantError, TimeoutError) as err:
            _LOGGER.warning("The radio could not be stopped: %s", type(err).__name__)

    def forget(self, pod: str) -> None:
        """The radio shall be silent; nothing that is planned starts it again."""
        self.on.pop(pod, None)
        if self.elsewhere.pop(pod, None):
            close(self.c.hass, pod)
        self.sent.pop(pod, None)
        self.silent.pop(pod, None)
        self.begun.discard(pod)
        self.restarts.pop(pod, None)
        # A planned start that fails goes on with the device itself.
        if (task := self.tasks.pop(pod, None)) and task is not asyncio.current_task():
            task.cancel()

    async def later(self, pod: str, station: Station, delay: float) -> None:
        """Whoever turns through the stations hears only the last one."""
        await asyncio.sleep(delay)
        if not self.c.active:
            return
        try:
            await self.play(pod, station)
        except (Denied, HomeAssistantError, TimeoutError) as err:
            _LOGGER.warning("A radio station could not be played: %s", err or type(err).__name__)

    def plan(self, pod: str, station: Station, delay: float) -> None:
        if task := self.tasks.get(pod):
            task.cancel()
        self.tasks[pod] = self.c.hass.async_create_task(self.later(pod, station, delay))

    async def turn(self, pod: str, step: int) -> Station | None:
        """Next or previous station; it is only shown unless the radio is on."""
        stations, station = self.of(pod), self.current(pod)
        if station is None:
            return None
        self.chosen[pod] = station = stations[(stations.index(station) + step) % len(stations)]
        if pod in self.on:
            self.on[pod] = station.id
            self.plan(pod, station, SETTLED)
        await self.show(pod)
        return station

    async def touched(self, pod: str, request: str) -> None:
        """Key of the display, or the end of what was playing."""
        try:
            self.c.verify_origin(pod)
        except Denied:
            return
        if request == "stop":
            # The device has already silenced its own player.
            if pod in self.elsewhere:
                await self.silence(pod)
            else:
                self.forget(pod)
        elif request in ("louder", "quieter"):
            await self.adjust(pod, 1 if request == "louder" else -1)
        elif request == "talk":
            await self.courtesy.begin(pod)
        elif request == "talked":
            await self.courtesy.end(pod)
        elif request == "ended":
            self.ended(pod)
        elif request == "play":
            await self.ready()
            if station := self.current(pod):
                self.on[pod] = station.id
                self.plan(pod, station, 0)
        elif request in ("next", "previous"):
            await self.turn(pod, 1 if request == "next" else -1)

    async def adjust(self, pod: str, step: int) -> None:
        """Volume of the other player; a device changes its own one itself."""
        if not self.other(pod):
            return
        try:
            await self.volume(pod, RadioOrder("change volume", value=step))
        except (Denied, HomeAssistantError, TimeoutError) as err:
            _LOGGER.warning("The volume of the radio could not be changed: %s", type(err).__name__)
        await self.show(pod)

    def ended(self, pod: str) -> None:
        """Start a station again that has broken off, for example because Home Assistant converted another sound."""
        station, now = self.chosen.get(pod), self.clock()
        if not station or self.on.get(pod) != station.id:
            self.on.pop(pod, None)
            return
        before = [moment for moment in self.restarts.get(pod, ()) if now - moment < SPAN]
        if len(before) >= RESTARTS:
            _LOGGER.warning("A radio station breaks off again and again and is not started any more")
            self.forget(pod)
            return
        self.restarts[pod] = [*before, now]
        self.plan(pod, station, PAUSE)

    @callback
    def service_called(self, event: Event) -> None:
        """Somebody uses the player "Radio" directly in Home Assistant, for example in the media browser."""
        service, data = event.data.get("service"), event.data.get("service_data") or {}
        if event.data.get("domain") != "media_player" or service not in {"media_stop", "play_media"}:
            return
        players = {player: pod for pod in self.c.options.get("pods", {}) if (player := self.own(pod))}
        others = set(self.elsewhere.values())
        if not players and not others:
            return
        found = async_extract_referenced_entity_ids(self.c.hass, TargetSelection(data))
        everything = data.get("entity_id") in (ENTITY_MATCH_ALL, [ENTITY_MATCH_ALL])
        targets = players.keys() if everything else found.referenced | found.indirectly_referenced
        for pod in [pod for pod, player in self.elsewhere.items() if player in targets]:
            # Something else is played there now; an announcement only interrupts.
            if service != "play_media" or self.sent.get(pod) != data.get("media_content_id") and not data.get("announce"):
                self.forget(pod)
                self.c.hass.async_create_task(self.show(pod))
        for player in targets & players.keys():
            pod, content = players[player], data.get("media_content_id")
            if service != "play_media":
                self.forget(pod)
            elif self.on.get(pod) != content:
                station = next((station for station in self.of(pod) if station.id == content), None)
                self.forget(pod)
                self.on[pod] = station.id if station else ""
                if station:
                    self.chosen[pod] = station
                self.c.hass.async_create_task(self.show(pod))

    # Sentences

    async def answer(self, pod: str, text: str) -> str | None:
        """None if the sentence is about something else."""
        if not self.offered(pod):
            return None
        on = pod in self.on or self.playing(pod)
        if not on and (other := next((other for other in roommates(self.c.options, pod) if self.playing(other)), None)):
            pod, on = other, True                       # the second device of the room plays it
        order = radio_order(text, on)
        if order.operation != "station":
            # "Radio" can also be a plug or another player that is released in this room.
            if order.operation in {"play", "stop"} and not on and self.other_radio(pod):
                return None
            return await self.carry_out(pod, order, on)
        await self.ready()
        names = {station.name: station for station in self.of(pod)}
        for name in order.names:
            if key(name) in map(key, self.terms):
                return await self.carry_out(pod, RadioOrder("play"), on)
            if found := meant(name, names):
                return await self.start(pod, names[found])
        if found := meant(order.whole, names, exactly=True):
            return await self.start(pod, names[found])
        if any(key(name).startswith(key(term)) for name in order.names for term in self.terms):
            return Refusal("Diesen Sender habe ich nicht gefunden.", "SENDER UNBEKANNT")
        return None

    def other_radio(self, pod: str) -> bool:
        area = self.c.verify_origin(pod)
        return any("radio" in self.c.hass.states.get(entity_id).name.casefold() for domain in ("media_player", "switch")
                   for entity_id in self.c.entities_of(domain, area) if self.c.permitted(pod, entity_id))

    async def carry_out(self, pod: str, order: RadioOrder, on: bool) -> str:
        if order.operation == "stop":
            if not on:
                return "Das Radio ist schon aus."
            await self.stop(pod)
            return CONFIRMED
        if order.operation == "playing":
            if not on:
                return "Das Radio ist aus."
            station = self.current(pod)
            return f"Es läuft {station.name}." if station and self.on.get(pod) != "" else "Diesen Sender kenne ich nicht."
        if order.operation in {"set volume", "change volume"}:
            return await self.volume(pod, order)
        await self.ready()
        stations = self.of(pod)
        if not stations:
            return NOTHING
        if order.operation == "stations":
            names = [station.name for station in stations[:NAMED]]
            more = len(stations) - len(names)
            if more:
                return f"{', '.join(names)} und {more} weitere."
            return f"{', '.join(names[:-1])} und {names[-1]}." if len(names) > 1 else f"Nur {names[0]}."
        station = self.current(pod)
        if order.operation in STEPS:
            station = stations[(stations.index(station) + STEPS[order.operation]) % len(stations)]
        elif order.operation != "play":
            raise Denied("unsupported operation")
        reply = await self.start(pod, station)
        return await self.at_level(pod, order.value) if reply == CONFIRMED and order.value is not None else reply

    async def at_level(self, pod: str, percent: int) -> str:
        """Volume of a station that was just started."""
        try:
            return await self.volume(pod, RadioOrder("set volume", value=percent))
        except (Denied, HomeAssistantError, TimeoutError) as err:
            _LOGGER.warning("The volume of the radio could not be changed: %s", err or type(err).__name__)
            return LEVEL_KEPT

    async def start(self, pod: str, station: Station) -> str:
        self.forget(pod)
        try:
            await self.play(pod, station)
        except (Denied, HomeAssistantError, TimeoutError) as err:
            _LOGGER.warning("A radio station could not be played: %s", err or type(err).__name__)
            return UNREACHABLE
        return CONFIRMED

    async def volume(self, pod: str, order: RadioOrder) -> str:
        """Only that of the radio; the voice of AKUDIKO stays as it is."""
        level = self.level(pod)
        if level is None:
            raise Denied("unavailable")
        wanted = max(0.0, min(1.0, order.value / 100 if order.operation == "set volume" else level + order.value * STEP))
        if order.operation == "change volume" and abs(wanted - level) < 0.01:
            return Refusal(f"{'Lauter' if order.value > 0 else 'Leiser'} geht das Radio nicht.", "GRENZE ERREICHT")
        if lowered := self.courtesy.lowered.get(pod):
            lowered.before = round(wanted, 2)           # heard as soon as the dialogue is over
        elif other := self.other(pod):
            await self.call(other, "volume_set", volume_level=round(wanted, 2))
        else:
            await self.m.set_pod_entity(pod, "media_player", RADIO_PLAYER, "volume_set", volume_level=round(wanted, 2))
        return CONFIRMED
