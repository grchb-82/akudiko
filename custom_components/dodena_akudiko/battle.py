"""The battle, a hidden game of the LCARS designs: the rules decide, the language model only tells the story.

The display holds the state of the game, see battle.yaml of the firmware. If it ends the battle, for
example because of an alarm, a call or a swipe, it clears the text and the game is over here as well.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import logging
import re
import time

from homeassistant.components import conversation
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from .battle_rules import KINDS, OPEN_SPACE, PLACES, Battle, Turn
from .battle_sentences import battle_order, starts_battle
from .const import AGENT_OPTION, BATTLE_NAME, DESIGN_NAME, DOMAIN, NIGHT_NAME
from .policy import Denied
from .refusal import Refusal

_LOGGER = logging.getLogger(__name__)
STORE_VERSION, STORE_KEY = 1, f"{DOMAIN}.battle"
DESIGNS = ("LCARS", "LCARS VOY", "LCARS LD")
SOUND_TIME = 1.7                       # seconds; the story begins after the sounds of the display
STORY_TIME = 5.0                       # seconds for the language model, afterwards the fixed sentences are used
LONGEST = 240                          # letters of a story
SETTLE = 1.5                           # seconds until the display has confirmed a new state
SOMEBODY = "AKUDIKO"                   # keeps the best score if no beacon is near
WRONG_DESIGN = Refusal("Die Zielerfassung gibt es nur in den LCARS-Designs.", "NUR LCARS")
AT_NIGHT = Refusal("Im Night Mode ruhen die Waffen.", "NIGHT MODE")
NOT_NOW = Refusal("Erst muss der Alarm beendet sein.", "ALARM AKTIV")
TOO_OLD = Refusal("Dafür braucht dieser AKUDIKO eine neuere Firmware.", "FIRMWARE ZU ALT")
OVER = "Das Gefecht ist vorbei. Bereit für das nächste?"
TASK = """Du bist die Bordstimme in einem kurzen, kindgerechten Weltraumspiel und erzählst dem Captain, was gerade passiert ist.
Antworte mit einem oder zwei kurzen gesprochenen Sätzen auf Deutsch, spannend und mit etwas Humor.
Halte dich genau an die Tatsachen. Erfinde keinen weiteren Treffer, keinen Sieg und keine Niederlage.
Niemand stirbt oder wird verletzt. Nenne keine Zahlen, stelle keine Frage, benutze keine Werkzeuge und keine Formatierung."""
# What an effect means, for the language model
FACTS = {
    "a": "Der Gegner taucht auf.", "p": "Unsere Phaser haben getroffen.", "P": "Unsere Phaser haben nicht getroffen.",
    "t": "Unser Torpedo hat getroffen.", "T": "Unser Torpedo ging vorbei.", "s": "Unsere Schilde sind jetzt oben.",
    "S": "Unsere Schilde sind jetzt unten.", "v": "Wir sind ausgewichen.", "e": "Der Gegner hat uns mit Strahlenwaffen getroffen.",
    "f": "Ein Torpedo des Gegners hat uns getroffen.", "g": "Der Gegner hat unsere Schilde getroffen, sie halten.",
    "k": "Ein Torpedo des Gegners hat unsere Schilde getroffen, sie halten.", "x": "Der Gegner hat uns verfehlt.",
    "c": "Der Gegner hat sich getarnt.", "h": "Unsere Technik hat Hilfsenergie gefunden.", "d": "Beim Gegner ist etwas durchgebrannt.",
    "w": "Der Gegner ist besiegt.", "l": "Wir müssen uns zurückziehen, der Einsatz ist verloren."}


def store(hass) -> Store:
    return Store(hass, STORE_VERSION, STORE_KEY)


def cleaned(story: str | None) -> str:
    """Whole spoken sentences of the language model without questions; empty if nothing useful is left."""
    text = " ".join(re.sub(r"[*_#`>|\[\]{}]+", " ", story or "").split())
    if not text or "AKUDIKO_" in (story or ""):
        return ""
    kept = ""
    for sentence in re.findall(r"[^.!?]+[.!?]+", text):
        if not sentence.strip().endswith("?") and len(kept) + len(sentence) <= LONGEST:
            kept += sentence
    return kept.strip()


@dataclass
class Game:
    """The battle at one device."""
    player: str
    battle: Battle = field(default_factory=Battle)
    serial: int = 0
    best: int = 0                      # points of the player before this voyage
    sent: float = 0                    # when the display got its last state
    talk: str | None = None            # conversation with the language model
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class Battles:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.store = store(management.c.hass)
        self.best: dict[str, int] | None = None       # name -> points, None until read from the store
        self.games: dict[str, Game] = {}

    def clear(self) -> None:
        self.games.clear()

    def running(self, pod: str | None) -> bool:
        """Whether the display still shows the battle."""
        game = self.games.get(pod)
        if game and time.monotonic() - game.sent > SETTLE and not self.m.state(pod, "text", BATTLE_NAME).startswith(f"{game.serial}|"):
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
        if not self.m.offers(pod, "text", BATTLE_NAME):
            return TOO_OLD
        if self.m.state(pod, "select", DESIGN_NAME) not in DESIGNS:
            return WRONG_DESIGN
        if self.m.state(pod, "switch", NIGHT_NAME) == "on":
            return AT_NIGHT
        if not self.m.quiet(pod):
            return NOT_NOW
        if self.best is None:
            self.best = dict((await self.store.async_load() or {}).get("best", {}))
        # The number differs from the one that an earlier game has left on the display.
        game = Game(self.player(pod), serial=int(time.time()) % 100000)
        self.games[pod] = game
        return await self.play(pod, game, "next")

    async def play(self, pod: str, game: Game, order: str) -> str:
        async with game.lock:
            battle = game.battle
            if order == "leave":
                return await self.leave(pod, game)
            if battle.over and order != "next":
                return OVER
            if order == "next" and battle.mission and not battle.over:
                return ""                  # a key that was pressed twice
            if order == "next" and not battle.won:
                game.best = self.best.get(game.player, 0)
            turn = self.carry_out(battle, order)
            if turn.refused:
                return turn.told[0]
            if battle.won:
                await self.record(game)
            if self.new_record(game):
                turn.told.insert(-1, f"Neuer Rekord für {game.player}!")
            await self.show(pod, game, turn)
            sounds = asyncio.create_task(asyncio.sleep(SOUND_TIME * len(turn.effects)))
            told = await self.story(game, turn)
            await sounds
            return told

    @staticmethod
    def carry_out(battle: Battle, order: str) -> Turn:
        if order == "next":
            return battle.next_mission()
        if order == "shields":                       # the key changes them
            return battle.raise_shields(not battle.shields)
        return {"phaser": battle.phaser, "torpedo": battle.torpedo, "evade": battle.evade,
                "shields up": lambda: battle.raise_shields(True),
                "shields down": lambda: battle.raise_shields(False)}[order]()

    async def leave(self, pod: str, game: Game) -> str:
        self.games.pop(pod, None)
        await self.m.set_pod_entity(pod, "text", BATTLE_NAME, "set_value", value="")
        points = game.battle.points
        return f"Rückzug. {points} Punkte, Rang {game.battle.rank}." if points else "Rückzug. Wir fliegen nach Hause."

    # Display

    async def show(self, pod: str, game: Game, turn: Turn) -> None:
        game.serial, game.sent = game.serial + 1, time.monotonic()
        await self.m.set_pod_entity(pod, "text", BATTLE_NAME, "set_value", value=self.encoded(game, turn))

    @staticmethod
    def encoded(game: Game, turn: Turn) -> str:
        """State for the display, see battle.h of the firmware."""
        battle, shape = game.battle, game.battle.shape
        effects = ",".join(f"{effect.code}:{effect.own}:{effect.foe}" for effect in turn.effects)
        numbers = (shape.arms, shape.length, shape.width, shape.hook, shape.ring, shape.turn)
        return "|".join(map(str, (
            game.serial, battle.name, KINDS.index(battle.kind), battle.place, battle.mission, battle.torpedoes,
            int(battle.shields), int(battle.hidden), ":".join(map(str, numbers)), effects, battle.points, battle.rank,
            int(Battles.new_record(game)))))

    # Voice

    async def story(self, game: Game, turn: Turn) -> str:
        """Told by the language model if it is quick enough; how a mission ends is always said in the same way."""
        fixed = " ".join(turn.told[-1 - self.new_record(game):]) if game.battle.over else ""
        story = await self.ask_model(game, turn)
        if not story:
            return " ".join(turn.told)
        return f"{story} {fixed}".strip()

    async def ask_model(self, game: Game, turn: Turn) -> str:
        from .conversation import selectable
        agent, hass = self.c.options.get(AGENT_OPTION), self.c.hass
        if not agent or not selectable(hass, agent):
            return ""
        battle = game.battle
        place = "" if battle.place == OPEN_SPACE else f" Ort: {PLACES[battle.place]}."
        facts = " ".join(FACTS[effect.code] for effect in turn.effects)
        ending = f" Ende: {battle.ending}" if battle.won else ""
        question = (f"Weltraumspiel, Mission {battle.mission}. Gegner: {battle.kind.name} „{battle.name}“ "
                    f"({battle.kind.people}, {battle.kind.note}).{place} Gerade passiert: {facts}{ending} Erzähle das.")
        try:
            async with asyncio.timeout(STORY_TIME):
                # Without a device the language model cannot switch anything.
                result = await conversation.async_converse(
                    hass, question, game.talk, Context(), language="de", agent_id=agent,
                    device_id=None, extra_system_prompt=TASK)
        except (HomeAssistantError, TimeoutError, ValueError) as err:
            _LOGGER.debug("The story of a battle was not told: %s", type(err).__name__)
            return ""
        game.talk = result.conversation_id
        if result.response.error_code is not None:
            return ""
        return cleaned(result.response.speech.get("plain", {}).get("speech"))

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

    async def record(self, game: Game) -> None:
        """Kept after every mission, so that a swipe or an alarm does not lose the points."""
        if game.battle.points > self.best.get(game.player, 0):
            self.best[game.player] = game.battle.points
            await self.store.async_save({"best": self.best})
