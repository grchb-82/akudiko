"""Rules of the battle, the hidden game of the LCARS designs. Pure logic, no Home Assistant.

Every mission has a new opponent with its own name, shape, tactics and surroundings. A won mission
leads to a stronger opponent, a lost one ends the voyage. Nobody dies: ships flee or give up.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from random import Random

FULL = 100                        # energy of both sides, percent
RANKS = ("Fähnrich", "Leutnant", "Commander", "Captain", "Admiral")
RANK_POINTS = (200, 600, 1300, 2500)          # for every rank after the first one
OPEN_SPACE, ASTEROIDS, ION_STORM, NEBULA = range(4)
PLACES = ("freier Raum", "Asteroidenfeld", "Ionensturm", "Nebel")
PLACE_NOTES = ("", "Vorsicht, überall Gestein.", "Der Sturm schwächt unsere Schilde.", "Im Nebel zielen wir schlechter.")
ENDINGS = ("Ihre Waffen sind ausgefallen. Sie bitten um Hilfe, Captain.", "Sie drehen ab und verschwinden im Warp.",
           "Sie senken die Schilde und ergeben sich.", "Sie melden sich: Ihr kämpft gut, wollen wir Freunde sein?")


@dataclass(frozen=True)
class Kind:
    name: str
    note: str
    people: str            # for the story of the language model
    phaser: float          # effect of our phasers
    aim: float             # share of our torpedoes that hit
    zeal: float            # share of the turns in which it shoots
    force: float           # effect of its weapons
    long: tuple[int, int]  # shape of the blades
    wide: tuple[int, int]
    hides: bool = False


KINDS = (
    Kind("Jäger", "wendig, aber dünn gepanzert", "ein unbekanntes Volk von Händlern und Piraten", 1.2, .58, .72, .9, (66, 84), (14, 24)),
    Kind("Kreuzer", "schwer gepanzert", "Borg", .75, .85, .62, 1.2, (80, 92), (20, 34)),
    Kind("Raider", "greift ständig an", "Klingonen", 1.1, .75, .9, .95, (78, 94), (24, 42)),
    Kind("Späher", "tarnt sich immer wieder", "Romulaner", 1.15, .7, .6, .9, (72, 92), (10, 18), hides=True),
)
BEGINNINGS = ("Quor", "Vass", "Tesk", "Hael", "Zyn", "Dro", "Ombr", "Krel", "Ily", "Sarn")
ENDS = ("ix", "oth", "une", "esh", "ado", "ak", "ir", "eon")


@dataclass(frozen=True)
class Effect:
    """One thing that the display shows and plays, with the energy of both sides afterwards."""
    code: str              # see FACTS in battle.py and battle.h of the firmware
    own: int
    foe: int


@dataclass
class Turn:
    """What has happened, for the display and for the ears."""
    effects: list[Effect] = field(default_factory=list)
    told: list[str] = field(default_factory=list)       # finished sentences, used without a language model
    refused: bool = False                               # nothing was done, for example with empty tubes


@dataclass
class Shape:
    arms: int
    length: int
    width: int
    hook: int
    ring: int
    turn: int


class Battle:
    def __init__(self, random: Random | None = None):
        self.random = random or Random()
        self.mission, self.points = 0, 0
        self.kind, self.place, self.name = KINDS[0], OPEN_SPACE, ""
        self.shape = Shape(3, 84, 22, -8, 0, 14)
        self.own = self.foe = FULL
        self.torpedoes = 0
        self.shields = self.hidden = False
        self.ending = ""

    @property
    def won(self) -> bool:
        return self.foe <= 0

    @property
    def lost(self) -> bool:
        return self.own <= 0

    @property
    def over(self) -> bool:
        return self.won or self.lost

    @property
    def rank(self) -> str:
        return RANKS[sum(self.points >= needed for needed in RANK_POINTS)]

    def between(self, low: float, high: float) -> float:
        return self.random.uniform(low, high)

    def next_mission(self) -> Turn:
        """The next opponent, or a new voyage after a defeat."""
        if self.lost:
            self.mission, self.points = 0, 0
        self.mission += 1
        before = self.kind, self.place
        while True:
            self.kind, self.place = self.random.choice(KINDS), self.random.randrange(len(PLACES))
            if (self.kind, self.place) != before:
                break
        self.name = self.random.choice(BEGINNINGS) + self.random.choice(ENDS)
        whole = lambda bounds: round(self.between(*bounds))
        self.shape = Shape(self.random.randint(2, 6), whole(self.kind.long), whole(self.kind.wide), whole((-32, 32)),
                           whole((36, 54)) if self.random.random() < .35 else 0, whole((0, 90)))
        self.own = self.foe = FULL
        self.torpedoes, self.shields, self.hidden, self.ending = self.random.randint(3, 5), False, False, ""
        opening = self.random.choice((
            f"Captain, ein {self.kind.name} nähert sich. Er nennt sich {self.name}.",
            f"Kontakt! Ein {self.kind.name} mit dem Namen {self.name} lädt seine Waffen.",
            f"Die {self.name} ruft uns: Dreht um, das ist unser Gebiet!",
            f"Ein {self.kind.name} fällt direkt vor uns aus dem Warp. Kennung {self.name}."))
        return Turn([self.effect("a")], [opening, PLACE_NOTES[self.place] or f"Scan: {self.kind.note}."])

    def effect(self, code: str) -> Effect:
        return Effect(code, self.own, self.foe)

    # Our turn

    def phaser(self) -> Turn:
        aim = .45 if self.hidden else .96
        return self.shoot("p", aim, self.between(12, 20) * self.kind.phaser * (.7 if self.shields else 1))

    def torpedo(self) -> Turn:
        if not self.torpedoes:
            return Turn(told=["Captain, die Torpedorohre sind leer. Uns bleiben die Phaser."], refused=True)
        self.torpedoes -= 1
        return self.shoot("t", self.kind.aim, self.between(25, 38))

    def shoot(self, code: str, aim: float, force: float) -> Turn:
        was_hidden, self.hidden = self.hidden, False
        lands = self.random.random() < aim * (.9 if self.place in (ASTEROIDS, NEBULA) else 1)
        weak_spot = lands and self.random.random() < .12
        if lands:
            self.foe = max(0, round(self.foe - force * (1.6 if weak_spot else 1)))
        turn = Turn([self.effect(code if lands else code.upper())])
        if self.won:
            self.ending = self.random.choice(ENDINGS)
            gained = 50 * self.mission + self.own + 15 * self.torpedoes
            self.points += gained
            turn.effects.append(self.effect("w"))
            turn.told += [self.ending, f"Mission {self.mission} geschafft, {self.points} Punkte. Bereit für die nächste Mission?"]
            return turn
        turn.told.append(
            self.missed(was_hidden) if not lands else "Schwachstelle getroffen! Dort fehlt ihnen die Panzerung." if weak_spot else
            self.random.choice(("Volltreffer! Ihre Hülle hat einen Riss.", "Der Torpedo sitzt. Bei denen flackert das Licht.",
                                f"Die {self.name} taumelt.") if code == "t" else
                               ("Treffer am Antrieb.", "Phaser im Ziel. Ihre Schilde geben nach.",
                                "Treffer. Sie funken etwas sehr Unhöfliches.")))
        return self.reply(turn)

    def missed(self, was_hidden: bool) -> str:
        if was_hidden:
            return "Wir haben auf einen Schatten geschossen, sie waren getarnt."
        if self.place == ASTEROIDS:
            return "Ein Asteroid war im Weg."
        return self.random.choice(("Vorbei! Sie sind im letzten Moment abgetaucht.", "Kein Treffer, Captain. Ich berechne neu.",
                                   "Daneben. Sie lachen über Funk."))

    def raise_shields(self, up: bool) -> Turn:
        if up == self.shields:
            return Turn(told=[f"Die Schilde sind schon {'oben' if up else 'unten'}."], refused=True)
        self.shields = up
        told = ("Schilde sind unten, volle Energie auf die Waffen." if not up else
                "Schilde sind oben, aber der Sturm frisst an ihnen." if self.place == ION_STORM else "Schilde sind oben.")
        return self.reply(Turn([self.effect("s" if up else "S")], [told]))

    def evade(self) -> Turn:
        told = self.random.choice(("Hart steuerbord! Festhalten.", "Wir tauchen unter ihnen durch.",
                                   "Wir verstecken uns hinter einem Asteroiden." if self.place == ASTEROIDS else "Rolle links, volle Kraft."))
        return self.reply(Turn([self.effect("v")], [told]), caution=.4)

    # Turn of the opponent, or an incident

    def reply(self, turn: Turn, caution: float = 1) -> Turn:
        chance = self.random.random()
        if chance < .08:
            self.own = min(FULL, self.own + 12)
            return self.add(turn, "h", "Die Technik hat Hilfsenergie gefunden.")
        if chance < .14:
            self.foe = max(5, self.foe - 9)
            return self.add(turn, "d", f"An Bord der {self.name} ist etwas durchgebrannt. Das waren nicht wir.")
        if self.kind.hides and not self.hidden and chance < .42:
            self.hidden = True
            return self.add(turn, "c", f"Die {self.name} hat sich getarnt. Ein Torpedo findet sie vielleicht trotzdem.")
        if self.random.random() > self.kind.zeal * caution:
            if self.random.random() < .6:
                return self.add(turn, "x", self.random.choice(("Ihr Schuss geht vorbei.", "Sie verfehlen uns ganz knapp.")))
            return turn
        heavy = self.random.random() < .35
        strength = .95 + .2 * (self.mission - 1)
        force = self.between(26, 32) if heavy else self.between(16, 27)
        kept = (.78 if self.place == ION_STORM else .58) if self.shields else 1
        self.own = max(0, round(self.own - force * self.kind.force * strength * kept))
        code = ("k" if heavy else "g") if self.shields else ("f" if heavy else "e")
        if self.lost:
            self.add(turn, code, "Volltreffer bei uns. Wir müssen uns zurückziehen, Captain.")
            return self.add(turn, "l", f"Der Einsatz endet in Mission {self.mission} mit {self.points} Punkten. Noch einmal?")
        return self.add(turn, code, self.random.choice(
            ("Treffer auf die Schilde. Sie halten.", "Die Schilde glühen, aber sie stehen.") if self.shields else
            ("Wir sind getroffen! Schilde hoch, Captain?", "Treffer bei uns. Der Kaffee ist auch hinüber.",
             "Schaden an Deck drei. Das Reparaturteam ist unterwegs.")))

    def add(self, turn: Turn, code: str, told: str) -> Turn:
        turn.effects.append(self.effect(code))
        turn.told.append(told)
        return turn
