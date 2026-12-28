"""The battle, a hidden game of the LCARS designs: battle_rules.py decides, the language model is the game master.

The display holds the state of the game, see battle.yaml of the firmware. If it ends the battle, for
example because of an alarm, a call or a swipe, it clears the text and the game is over here as well.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import logging
from random import Random
import re
import time

from homeassistant.components import conversation
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from .battle_master import (
    MISSION_TASK, ORDER_TASK, SHIP_TASK, STORY_TASK, Tale, honest, mission_question, order_question, read_mission, read_tale, ship_question,
    story_question, with_ship)
from .battle_peoples import BLUEPRINT, Peoples
from .battle_rules import AIMED, KINDS, NOTHING, RADIO, Battle, Mission, Turn
from .battle_sentences import asks_for_report, battle_order, free_order, guessed_idea, names_of, starts_battle, to_them
from .const import AGENT_OPTION, BATTLE_FREQUENCY_NAME, BATTLE_NAME, BATTLE_SHIP_NAME, DESIGN_NAME, DOMAIN, NIGHT_NAME
from .policy import Denied
from .refusal import Refusal

_LOGGER = logging.getLogger(__name__)
STORE_VERSION, STORE_KEY = 1, f"{DOMAIN}.battle"
DESIGNS = ("LCARS", "LCARS VOY", "LCARS LD")
SOUND_TIME, SILENT_SHARE = 1.7, .55     # seconds of an effect with a sound, and the share without one; the story begins afterwards
SOUNDING = "apPtTegxfk"                # effects with a sound, see battle.yaml of the firmware
STORY_TIME = 5.0                       # seconds for the language model, afterwards the fixed sentences are used
MISSION_TIME = 40.0                    # for a mission that is prepared while another one is running
SETTLE = 1.5                           # seconds until the display has confirmed a new state
LONGEST_STATE = 250                    # bytes; an ESPHome text accepts 255
SOMEBODY = "AKUDIKO"                   # keeps the best score if no beacon is near
TUNING = {"higher": 1, "lower": -1, "tune": 0}
WRONG_DESIGN = Refusal("Die Zielerfassung gibt es nur in den LCARS-Designs.", "NUR LCARS")
AT_NIGHT = Refusal("Im Night Mode ruhen die Waffen.", "NIGHT MODE")
NOT_NOW = Refusal("Erst muss der Alarm beendet sein.", "ALARM AKTIV")
TOO_OLD = Refusal("Dafür braucht dieser AKUDIKO eine neuere Firmware.", "FIRMWARE ZU ALT")
OVER = "Das Gefecht ist vorbei. Bereit für das nächste?"
NOT_TUNED = "Die Erfassung ist auch so gut, Captain."


def store(hass) -> Store:
    return Store(hass, STORE_VERSION, STORE_KEY)


@dataclass
class Game:
    """The battle at one device."""
    player: str
    battle: Battle = field(default_factory=Battle)
    serial: int = 0
    best: int = 0                      # points of the player before this voyage
    sent: float = 0                    # when the display got its last state
    talk: str | None = None            # conversation with the language model, a new one for every mission
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class Battles:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.store = store(management.c.hass)
        self.best: dict[str, int] | None = None       # name -> points, None until read from the store
        self.peoples = Peoples()
        self.prepared: Mission | None = None          # the next mission, for whoever plays it
        self.preparing: asyncio.Task | None = None
        self.games: dict[str, Game] = {}

    def clear(self) -> None:
        self.games.clear()
        if self.preparing:
            self.preparing.cancel()

    def shown(self, pod: str, game: Game) -> bool:
        """Whether the display still has the last state."""
        return self.m.state(pod, "text", BATTLE_NAME).startswith(f"{game.serial}|")

    def running(self, pod: str | None) -> bool:
        game = self.games.get(pod)
        if game and time.monotonic() - game.sent > SETTLE and not self.shown(pod, game):
            del self.games[pod]
            return False
        return game is not None

    # Orders

    async def answer(self, pod: str, text: str) -> str | None:
        """Answer to a spoken order, or None if the sentence has nothing to do with the battle."""
        if self.running(pod):
            order = battle_order(text)
            if order is None and starts_battle(text):
                order = "next"
            game = self.games[pod]
            foe = names_of(game.battle.people.spoken, game.battle.name)
            if order is None and asks_for_report(text, foe):
                return OVER if game.battle.over else game.battle.report()
            if order is None and not game.battle.over and free_order(text, foe):
                return await self.play(pod, game, "free", text)
            # "Weiter", "ja" and "nein" may mean something else in the middle of a battle.
            if order is None or order in ("next", "no") and not game.battle.over:
                return None
            return await self.play(pod, game, "leave" if order == "no" else order)
        return await self.start(pod) if starts_battle(text) else None

    async def touched(self, pod: str, order: str) -> None:
        """A key on the display; what has happened is announced."""
        if not self.running(pod) or (game := self.games[pod]).lock.locked():
            return                         # the display is still busy with the order before
        try:
            if (told := await self.play(pod, game, order)) and self.running(pod):
                await self.announce(pod, told)
        except (Denied, HomeAssistantError, TimeoutError):
            _LOGGER.debug("The battle could not be continued")

    async def start(self, pod: str) -> str:
        if not self.m.offers(pod, "text", BATTLE_SHIP_NAME):
            return TOO_OLD
        if self.m.state(pod, "select", DESIGN_NAME) not in DESIGNS:
            return WRONG_DESIGN
        if self.m.state(pod, "switch", NIGHT_NAME) == "on":
            return AT_NIGHT
        if not self.m.quiet(pod):
            return NOT_NOW
        if self.best is None:
            stored = await self.store.async_load() or {}
            self.best, self.peoples = dict(stored.get("best", {})), Peoples(stored)
        # The number differs from the one that an earlier game has left on the display.
        game = Game(self.player(pod), Battle(peoples=self.peoples), serial=int(time.time()) % 100000)
        self.games[pod] = game
        return await self.play(pod, game, "next")

    async def play(self, pod: str, game: Game, order: str, text: str = "") -> str:
        async with game.lock:
            battle = game.battle
            if order == "leave":
                return await self.leave(pod, game)
            if battle.over and order != "next":
                return OVER
            if order == "next" and battle.mission and not battle.over:
                return ""                  # a key that was pressed twice
            battle.frequency = self.frequency(pod, battle.frequency)
            if order in TUNING:
                return await self.tune(pod, battle, TUNING[order])
            if order == "next":
                turn, told = self.next_mission(game)
            elif order == "free":
                turn, told = await self.improvise(game, text), True
            else:
                turn, told = self.carry_out(battle, order), False
            if turn.refused:
                return turn.told[0]
            if battle.over:
                await self.finish(game)
            if self.new_record(game):
                turn.told.insert(-1, f"Neuer Rekord für {game.player}!")
            if order == "next" and battle.drawing == BLUEPRINT:
                await self.m.set_pod_entity(pod, "text", BATTLE_SHIP_NAME, "set_value", value=battle.people.blueprint)
            await self.show(pod, game, turn)
            sounds = asyncio.create_task(asyncio.sleep(
                SOUND_TIME * sum(1 if effect.code in SOUNDING else SILENT_SHARE for effect in turn.effects)))
            speech = self.fixed(turn) if told else await self.story(pod, game, turn)
            if order == "next" and not re.search(battle.people.spoken, speech, re.IGNORECASE):
                speech = f"{speech} Das sind die {battle.people.name}."
            await sounds
            return speech

    @staticmethod
    def carry_out(battle: Battle, order: str) -> Turn:
        if order == "shields":                       # the key changes them
            return battle.raise_shields(not battle.shields)
        return {"phaser": battle.phaser, "torpedo": battle.torpedo, "evade": battle.evade, "scan": battle.scan,
                "retune shields": battle.retune_shields,
                "shields up": lambda: battle.raise_shields(True),
                "shields down": lambda: battle.raise_shields(False)}[order]()

    async def improvise(self, game: Game, order: str) -> Turn:
        """A free order; the language model tells what it means, the rules decide what it changes."""
        battle = game.battle
        radio = to_them(order, names_of(battle.people.spoken, battle.name))
        answer = await self.ask_model(ORDER_TASK, order_question(battle, order), game)
        tale = read_tale(answer) if answer else Tale()
        story, refusal = (self.checked(battle, text) for text in (tale.story, tale.refusal))
        idea = guessed_idea(order) if tale.idea == NOTHING and tale.unclear else tale.idea
        # The opponent has its own captain: an order to it is a radio message that may be refused.
        if radio or tale.to_them and idea != AIMED:
            idea = RADIO
        return battle.improvise(idea, tale.strength if tale.story else 2, honest(story), refusal)

    def checked(self, battle: Battle, story: str) -> str:
        """Nothing if the language model has mixed up the opponent with another people."""
        return "" if self.peoples.others_in(story, battle.people) else story

    async def leave(self, pod: str, game: Game) -> str:
        self.games.pop(pod, None)
        await self.m.set_pod_entity(pod, "text", BATTLE_NAME, "set_value", value="")
        points = game.battle.points
        return f"Rückzug. {points} Punkte, Rang {game.battle.rank}." if points else "Rückzug. Wir fliegen nach Hause."

    # Lock on the target

    def frequency(self, pod: str, usual: int) -> int:
        """Our frequency, which can also be set on the display."""
        try:
            return round(float(self.m.state(pod, "number", BATTLE_FREQUENCY_NAME)))
        except ValueError:
            return usual

    async def tune(self, pod: str, battle: Battle, way: int) -> str:
        if not battle.tuned:
            return NOT_TUNED
        battle.tune(way)
        await self.m.set_pod_entity(pod, "number", BATTLE_FREQUENCY_NAME, "set_value", value=battle.frequency)
        return f"Erfassung {battle.lock} Prozent."

    # Missions

    def next_mission(self, game: Game) -> tuple[Turn, bool]:
        """The next opponent, and whether the language model has already told how the mission begins."""
        battle, mission = game.battle, self.prepared
        if battle.lost or not battle.mission:
            game.best = self.best.get(game.player, 0)
        if mission:
            mission.opening = "" if self.peoples.others_in(mission.opening, mission.people) else mission.opening
        game.talk = None                   # otherwise the model goes on with the opponent before
        turn = battle.next_mission(mission)
        accepted = mission is not None and battle.people.name == mission.people.name
        if accepted:
            self.prepared = None
        self.prepare(game)
        return turn, accepted and bool(mission.opening)

    def prepare(self, game: Game) -> None:
        """The language model invents the next mission while this one is played."""
        if self.prepared is None and (self.preparing is None or self.preparing.done()):
            self.preparing = self.c.hass.async_create_background_task(self.invent(game), "akudiko_battle")

    async def invent(self, game: Game) -> None:
        battle, random = game.battle, Random()
        people = self.peoples.next(random, battle.mission + 1, battle.people.name)
        if people and people.adapts:
            return                         # the rules introduce them themselves
        mission = read_mission(await self.ask_model(MISSION_TASK, mission_question(people), within=MISSION_TIME), people, random)
        if mission and self.peoples.get(mission.people.name) is None:
            mission.people = with_ship(mission.people, await self.ask_model(SHIP_TASK, ship_question(mission), within=MISSION_TIME))
        self.prepared = mission

    # Display

    async def show(self, pod: str, game: Game, turn: Turn, again: bool = False) -> None:
        """A new number starts the effects; with the same one only the values change."""
        game.serial, game.sent = game.serial + (not again), time.monotonic()
        await self.m.set_pod_entity(pod, "text", BATTLE_NAME, "set_value", value=self.encoded(game, turn))

    @staticmethod
    def encoded(game: Game, turn: Turn) -> str:
        """State for the display, see battle.h of the firmware."""
        battle, people, shape = game.battle, game.battle.people, game.battle.shape
        ship = (battle.drawing, KINDS.index(battle.kind), battle.size, shape.arms, shape.length, shape.width, shape.hook, shape.ring, shape.turn)
        effects = [f"{effect.code}:{effect.own}:{effect.foe}:{effect.own_shield}:{effect.foe_shield}" for effect in turn.effects]
        while True:
            text = "|".join(map(str, (
                game.serial, battle.name, people.name, people.color, people.sound, ":".join(map(str, ship)), battle.place, battle.mission,
                battle.torpedoes, int(battle.shields), int(battle.hidden), battle.pose, battle.foe_frequency if battle.tuned else -1,
                battle.disturbance, ",".join(effects), battle.points, battle.rank, int(Battles.new_record(game)))))
            if len(text.encode()) <= LONGEST_STATE or len(effects) < 3:
                return text
            del effects[1]                 # the beginning and the end are more important

    # Voice

    @staticmethod
    def fixed(turn: Turn) -> str:
        """The finished sentences; if the mission is over, the last one is a question."""
        *told, last = turn.told
        return " ".join([*told, *turn.always, last] if last.endswith("?") else [*told, last, *turn.always])

    async def story(self, pod: str, game: Game, turn: Turn) -> str:
        """Told by the language model if it is quick enough; values and the end of a mission are always said in the same way."""
        battle = game.battle
        answer = await self.ask_model(STORY_TASK, story_question(battle, turn), game)
        tale = read_tale(answer) if answer else Tale()
        if tale.plan is not None and self.shown(pod, game) and battle.persuade_plan(tale.plan):
            await self.show(pod, game, turn, again=True)
        story = self.checked(battle, tale.story if battle.over else honest(tale.story))
        if not story:
            return self.fixed(turn)
        ending = turn.told[-1 - self.new_record(game):] if battle.over else []
        return " ".join([story, *turn.always, *ending])

    async def ask_model(self, task: str, question: str, game: Game | None = None, within: float | None = None) -> str:
        """Answer of the language model, or nothing if there is none or it is too slow. Only a game has a memory."""
        from .conversation import selectable
        agent, hass = self.c.options.get(AGENT_OPTION), self.c.hass
        if not agent or not selectable(hass, agent):
            return ""
        try:
            async with asyncio.timeout(within or STORY_TIME):
                # Without a device the language model cannot switch anything.
                result = await conversation.async_converse(
                    hass, question, game.talk if game else None, Context(), language="de", agent_id=agent,
                    device_id=None, extra_system_prompt=task)
        except (HomeAssistantError, TimeoutError, ValueError) as err:
            _LOGGER.debug("The language model has not answered in a battle: %s", type(err).__name__)
            return ""
        if game:
            game.talk = result.conversation_id
        if result.response.error_code is not None:
            return ""
        return str(result.response.speech.get("plain", {}).get("speech") or "")

    async def announce(self, pod: str, text: str) -> None:
        satellite = self.m.greeting.satellite(pod)
        if satellite is not None and self.m.quiet(pod):
            await self.c.hass.services.async_call(
                "assist_satellite", "announce",
                {"entity_id": satellite, "message": text, "preannounce": False}, blocking=True)

    # Best score

    def player(self, pod: str) -> str:
        """Person who is closest to the device."""
        label = self.m.crew.closest(pod)
        return self.m.presence.person_name(label) or label if label else SOMEBODY

    @staticmethod
    def new_record(game: Game) -> bool:
        """Said only when the voyage is over."""
        return game.battle.lost and game.battle.points > game.best

    async def finish(self, game: Game) -> None:
        """Kept after every mission, so that a swipe or an alarm does not lose the points."""
        battle = game.battle
        if battle.points > self.best.get(game.player, 0):
            self.best[game.player] = battle.points
        await self.store.async_save({"best": self.best, **self.peoples.stored()})
