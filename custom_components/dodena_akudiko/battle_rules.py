"""Rules of the battle, the hidden game of the LCARS designs. Pure logic, no Home Assistant.

Every mission has a new opponent with its own people, ship, tactics and surroundings. A won mission
leads to a stronger opponent, a lost one ends the voyage. Nobody dies: ships flee or give up.
The language model may propose what the opponent does and what a free order means; how much that
changes is always decided here.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from random import Random

from .battle_peoples import People, Peoples, by_dice

FULL = 100                        # energy and shields of both sides, percent
RANKS = ("Fähnrich", "Leutnant", "Commander", "Captain", "Admiral")
RANK_POINTS = (200, 600, 1300, 2500)          # for every rank after the first one
OPEN_SPACE, ASTEROIDS, ION_STORM, NEBULA = range(4)
PLACES = ("freier Raum", "Asteroidenfeld", "Ionensturm", "Nebel")
PLACE_NOTES = ("", "Vorsicht, überall Gestein.", "Der Sturm schwächt unsere Schilde und die Erfassung.", "Im Nebel ist die Erfassung schlechter.")
PEACE = "Sie melden sich: Ihr kämpft gut, wollen wir Freunde sein?"
ENDINGS = ("Ihre Waffen sind ausgefallen. Sie bitten um Hilfe, Captain.", "Sie drehen ab und verschwinden im Warp.",
           "Sie senken die Schilde und ergeben sich.", PEACE)

# What the opponent is up to; the display shows it by the position of its wings.
CRUISE, ATTACK, RETREAT = range(3)
STUCK = 3                         # added when one of the wings is damaged

# Frequencies run from 0 to 100. The nearer ours is to theirs, the better is the lock on the target.
FREQUENCIES, SPAN, STEP = 100, 50, 10
WORST_LOCK, BEST_LOCK = 10, 100
TUNED_FROM = 3                    # first mission in which the frequency matters
BORG_TURNS = 8                    # so long we have to hold out against an opponent that adapts

# Meaning of a free order. The language model chooses one of them, see battle_master.py.
WEAPONS, SHIELDS, REPAIR, SCAN, AIMED, JAMMING, RADIO, FEINT, NOTHING = (
    "waffen", "schilde", "reparatur", "scan", "ziel", "störung", "funk", "finte", "nichts")
IDEAS = (WEAPONS, SHIELDS, REPAIR, SCAN, AIMED, JAMMING, RADIO, FEINT, NOTHING)


@dataclass(frozen=True)
class Kind:
    name: str
    note: str
    phaser: float          # effect of our phasers
    agility: float         # share of our torpedoes that it dodges even with a perfect lock
    zeal: float            # share of the turns in which it attacks
    force: float           # effect of its weapons
    shields: int
    size: int              # pixels from the middle to the farthest corner
    long: tuple[int, int]  # shape of the wings
    wide: tuple[int, int]
    hides: bool = False


KINDS = (
    Kind("Jäger", "klein und wendig, mit Torpedos kaum zu treffen", 1.15, .70, .62, .95, 30, 24, (66, 84), (14, 24)),
    Kind("Kreuzer", "groß, langsam und schwer gepanzert", .85, .05, .55, 1.2, 60, 39, (80, 92), (20, 34)),
    Kind("Raider", "greift ständig an", 1.05, .40, .78, 1.0, 45, 31, (78, 94), (24, 42)),
    Kind("Späher", "flink und schwer zu orten", 1.1, .60, .55, .95, 35, 27, (72, 92), (10, 18), hides=True),
)
BEGINNINGS = ("Quor", "Vass", "Tesk", "Hael", "Zyn", "Dro", "Ombr", "Krel", "Ily", "Sarn")
ENDS = ("ix", "oth", "une", "esh", "ado", "ak", "ir", "eon")


@dataclass(frozen=True)
class Effect:
    """One thing that the display shows and plays, with the energy and shields of both sides afterwards."""
    code: str              # see FACTS in battle_master.py and battle.h of the firmware
    own: int
    foe: int
    own_shield: int
    foe_shield: int


@dataclass
class Turn:
    """What has happened, for the display and for the ears."""
    effects: list[Effect] = field(default_factory=list)
    told: list[str] = field(default_factory=list)       # finished sentences, used without a language model
    always: list[str] = field(default_factory=list)     # values that are said after every story
    refused: bool = False                               # nothing was done, for example with empty tubes


@dataclass
class Shape:
    arms: int
    length: int
    width: int
    hook: int
    ring: int
    turn: int


@dataclass
class Mission:
    """What the language model has prepared for a mission; everything may be missing."""
    people: People
    ship: str = ""
    opening: str = ""
    place: int | None = None


class Battle:
    def __init__(self, random: Random | None = None, peoples: Peoples | None = None):
        self.random = random or Random()
        self.peoples = peoples or Peoples()
        self.mission, self.points = 0, 0
        self.people, self.drawing, self.kind = by_dice(Random(1)), 0, KINDS[0]
        self.place, self.name, self.size = OPEN_SPACE, "", KINDS[0].size
        self.shape = Shape(3, 84, 22, -8, 0, 14)
        self.frequency = self.foe_frequency = FREQUENCIES // 2
        self.own = FULL
        self.begin()

    def begin(self) -> None:
        """Everything that is new in every mission."""
        self.own = self.foe = self.own_shield = FULL
        self.foe_shield = 0
        self.torpedoes = self.turns = 0
        self.shields = self.hidden = self.damaged = self.escaped = self.scanned = self.evading = False
        self.intent, self.ending = CRUISE, ""
        self.boost = 1.0                       # of our next shot
        self.retuned = self.retunings = 0      # turns in which our shields surprise them, and how often we did this
        self.jammed = 0                        # turns in which they disturb our lock
        self.used: dict[str, int] = {}         # how often they have already seen a weapon or an idea
        self.attacks = 0

    @property
    def won(self) -> bool:
        return self.foe <= 0

    @property
    def lost(self) -> bool:
        return self.own <= 0

    @property
    def over(self) -> bool:
        return self.won or self.lost or self.escaped

    @property
    def rank(self) -> str:
        return RANKS[sum(self.points >= needed for needed in RANK_POINTS)]

    @property
    def pose(self) -> int:
        return self.intent + STUCK * self.damaged

    def between(self, low: float, high: float) -> float:
        return self.random.uniform(low, high)

    def effect(self, code: str) -> Effect:
        return Effect(code, self.own, self.foe, self.own_shield, self.foe_shield)

    def add(self, turn: Turn, code: str, told: str = "") -> Turn:
        turn.effects.append(self.effect(code))
        if told:
            turn.told.append(told)
        return turn

    # Lock on the target; the display calculates it in the same way, see Game::lock in battle.h.

    @property
    def tuned(self) -> bool:
        """Whether the frequency matters."""
        return self.mission >= TUNED_FROM

    @property
    def disturbance(self) -> int:
        return ((0, 0, 15, 20)[self.place] + 40 * self.hidden + 15 * bool(self.jammed) + 10 * self.evading - 25 * self.scanned)

    @property
    def lock(self) -> int:
        fit = max(0, 100 - abs(self.frequency - self.foe_frequency) * 100 // SPAN) if self.tuned else 100
        return max(WORST_LOCK, min(BEST_LOCK, fit - self.disturbance))

    def tune(self, way: int) -> None:
        """Up, down, or an automatic attempt that comes close; it takes no turn."""
        if way:
            wanted = self.frequency + way * STEP
        else:
            wanted = self.foe_frequency + self.random.choice((-1, 1)) * self.random.randint(5, 14)
        self.frequency = max(0, min(FREQUENCIES, wanted))

    def change_frequency(self) -> None:
        self.foe_frequency = self.random.randint(10, 90)

    # Missions

    def next_mission(self, prepared: Mission | None = None) -> Turn:
        """The next opponent, or a new voyage after a defeat."""
        if self.lost:
            self.mission, self.points = 0, 0
        self.mission += 1
        before = self.people.name if self.name else ""
        people = self.peoples.next(self.random, self.mission, before)
        if prepared and prepared.people.name != before and not (people and people.adapts):
            people = prepared.people
        else:
            prepared = None
            people = people or by_dice(self.random)
        self.people = self.peoples.remember(people) if people.invented else people
        self.begin()
        self.drawing, kind = self.random.choice(self.people.ships)
        self.kind = KINDS[kind]
        self.size = self.kind.size + self.random.randint(-2, 2)
        self.place = self.random.randrange(len(PLACES)) if prepared is None or prepared.place is None else prepared.place
        self.name = prepared and prepared.ship or self.new_name()
        whole = lambda bounds: round(self.between(*bounds))
        self.shape = Shape(self.random.randint(2, 6), whole(self.kind.long), whole(self.kind.wide), whole((-32, 32)),
                           whole((36, 54)) if self.random.random() < .35 else 0, whole((0, 90)))
        self.foe_shield, self.torpedoes = self.kind.shields, self.random.randint(3, 5)
        self.change_frequency()
        self.plan()
        turn = self.add(Turn(), "a", prepared and prepared.opening or self.opening())
        if note := PLACE_NOTES[self.place]:
            turn.told.append(note)
        if (friend := self.peoples.ally(self.random)) and self.random.random() < .3:
            self.torpedoes += 1
            turn.always.append(f"Von unseren Freunden, den {friend.name}, haben wir noch einen Torpedo.")
        return turn

    def new_name(self) -> str:
        """Never the name of the ship before."""
        while (name := self.random.choice(BEGINNINGS) + self.random.choice(ENDS)) == self.name:
            pass
        return name

    def opening(self) -> str:
        if self.people.adapts:
            return f"Captain, die {self.people.name}. {self.random.choice(self.people.calls)} Wir müssen nur lange genug durchhalten."
        ship = {"Jäger": "Ein Jäger", "Kreuzer": "Ein Kreuzer", "Raider": "Ein Raider", "Späher": "Ein Späher"}[self.kind.name]
        first = self.random.choice((f"{ship} der {self.people.name} nähert sich, die {self.name}.",
                                    f"Kontakt! {ship} der {self.people.name} mit dem Namen {self.name} lädt die Waffen.",
                                    f"{ship} der {self.people.name} fällt direkt vor uns aus dem Warp. Kennung {self.name}."))
        return f"{first} Sie funken: {self.random.choice(self.people.calls)}" if self.people.calls else first

    # Our turn

    def phaser(self) -> Turn:
        return self.shoot("p", self.between(14, 22) * self.kind.phaser * (.8 if self.shields else 1), .30 + .0068 * self.lock)

    def torpedo(self) -> Turn:
        if not self.torpedoes:
            return Turn(told=["Captain, die Torpedorohre sind leer. Uns bleiben die Phaser."], refused=True)
        self.torpedoes -= 1
        agility = self.kind.agility * (.5 if self.damaged or self.intent == RETREAT else 1)
        return self.shoot("t", self.between(30, 44), (1 - agility) * (.25 + .0075 * self.lock))

    def shoot(self, code: str, force: float, chance: float, aimed: float = 0) -> Turn:
        """"aimed" is the additional effect on the weak spot; without it only a lucky shot finds the spot."""
        was_hidden, self.hidden = self.hidden, False
        lands = self.random.random() < chance * (.9 if self.place == ASTEROIDS else 1)
        weak_spot = lands and (bool(aimed) or self.random.random() < (.2 if self.scanned else .1))
        force *= self.boost * (1 + (aimed or .5) * weak_spot)
        if self.people.adapts and lands:
            force *= .5 ** self.used.get(code, 0)
        self.boost = 1.0
        had_shields = self.foe_shield > 0
        if lands:
            self.hit_foe(force, weak_spot)
        turn = self.add(Turn(), code if lands else code.upper())
        if self.won:
            return self.win(turn, self.random.choice(ENDINGS[:2] if self.people.proud else ENDINGS))
        turn.told.append(
            self.missed(was_hidden, code) if not lands else f"Schwachstelle getroffen, das war ihr {self.people.weakness}!" if weak_spot
            else self.random.choice(("Volltreffer! Ihre Hülle hat einen Riss.", "Der Torpedo sitzt. Bei denen flackert das Licht.",
                                     f"Die {self.name} taumelt.") if code == "t" else
                                    ("Treffer am Heck.", "Phaser im Ziel.", "Treffer. Sie funken etwas sehr Unhöfliches.")))
        if had_shields and not self.foe_shield:
            self.add(turn, "y", "Ihre Schilde sind zusammengebrochen.")
        if lands and not self.damaged and (weak_spot or force > 30 and self.random.random() < .5):
            self.damaged = True
        if lands and self.people.adapts:
            self.used = {code: self.used.get(code, 0) + 1}     # what they have got used to before is forgotten
            self.change_frequency()
            self.add(turn, "u", f"Die {self.people.name} passen sich an und wechseln die Frequenz.")
        return self.reply(turn)

    def hit_foe(self, force: float, through: bool) -> None:
        kept = 0 if through else min(self.foe_shield, force * .85)
        self.foe_shield = max(0, round(self.foe_shield - kept))
        self.foe = max(0, round(self.foe - (force - kept)))

    def win(self, turn: Turn, ending: str) -> Turn:
        self.foe, self.ending = 0, ending
        self.points += 50 * self.mission + self.own + 15 * self.torpedoes
        self.peoples.met(self.people, 2 if ending == PEACE else 0,
                         "Beim letzten Mal wurde Frieden geschlossen." if ending == PEACE else "Beim letzten Mal haben sie gegen uns verloren.")
        self.add(turn, "w")
        turn.told += [ending, f"Mission {self.mission} geschafft, {self.points} Punkte. Bereit für die nächste Mission?"]
        return turn

    def missed(self, was_hidden: bool, code: str) -> str:
        if was_hidden:
            return "Wir haben auf einen Schatten geschossen, sie waren getarnt."
        if self.lock < 50:
            return "Vorbei. Die Erfassung ist zu ungenau, Captain."
        if self.place == ASTEROIDS:
            return "Ein Asteroid war im Weg."
        if code == "t" and self.kind.agility > .5:
            return "Der Torpedo kommt nicht hinterher, sie sind zu wendig."
        return self.random.choice(("Vorbei! Sie sind im letzten Moment abgetaucht.", "Kein Treffer, Captain. Ich berechne neu.",
                                   "Daneben. Sie lachen über Funk."))

    def raise_shields(self, up: bool) -> Turn:
        if up == self.shields:
            return Turn(told=[f"Die Schilde sind schon {'oben' if up else 'unten'}."], refused=True)
        if up and self.own_shield < 10:
            return Turn(told=["Die Schilde müssen erst laden, Captain."], refused=True)
        self.shields = up
        told = ("Schilde sind unten, volle Energie auf die Waffen." if not up else
                "Schilde sind oben, aber der Sturm frisst an ihnen." if self.place == ION_STORM else "Schilde sind oben.")
        return self.reply(self.add(Turn(), "s" if up else "S", told))

    def retune_shields(self) -> Turn:
        """A new frequency of our shields; they need two turns to get used to it."""
        self.retuned, self.retunings = 3, self.retunings + 1
        return self.reply(self.add(Turn(), "q", "Neue Schildfrequenz. Darauf müssen sie sich erst einstellen."))

    def evade(self) -> Turn:
        told = self.random.choice(("Hart steuerbord! Festhalten.", "Wir tauchen unter ihnen durch.",
                                   "Wir verstecken uns hinter einem Asteroiden." if self.place == ASTEROIDS else "Rolle links, volle Kraft."))
        return self.reply(self.add(Turn(), "v", told), caution=.35, evading=True)

    def scan(self) -> Turn:
        if self.scanned:
            return Turn(told=[f"Der Scan liegt schon vor. Ihre Schwachstelle ist: {self.people.weakness}."], refused=True)
        self.scanned = True
        return self.reply(self.add(Turn(), "i", f"Scan: {self.kind.name}, {self.kind.note}. Ihre Schwachstelle ist: {self.people.weakness}."))

    # Free orders

    def improvise(self, idea: str, strength: int = 2, told: str = "", refusal: str = "") -> Turn:
        """A free order. "strength" from 1 to 3 tells how clever it is; repeated ideas lose their effect.

        "refusal" is the answer of the opponent to a radio message that has not persuaded it.
        """
        before = self.used_ideas(idea)
        power = max(1, min(3, strength)) / (1 + before)
        if self.people.adapts and not before:
            self.used = {name: times for name, times in self.used.items() if name in IDEAS}      # surprised for a moment
        if idea == AIMED:
            turn = self.shoot("p", self.between(14, 22) * self.kind.phaser * (.8 if self.shields else 1),
                              .15 + .0068 * self.lock, aimed=.3 + .3 * power)
            if told:
                turn.told.insert(0, told)
            return turn
        if idea == SCAN:
            turn = self.scan()
            if told and not turn.refused:
                turn.told.insert(0, told)
            return turn
        turn, caution = Turn(), 1.0
        if idea == WEAPONS:
            self.boost = 1 + .25 * power
            self.own_shield = max(0, round(self.own_shield - 6 * power))
            told = told or "Mehr Energie auf die Waffen. Der nächste Schuss wird stärker."
        elif idea == SHIELDS:
            self.own_shield, self.shields = min(FULL, round(self.own_shield + 10 * power)), True
            told = told or "Mehr Energie auf die Schilde."
        elif idea == REPAIR:
            self.own = min(FULL, round(self.own + 5 * power))
            told = told or "Die Technik flickt, was sie kann."
        elif idea == JAMMING:
            if self.random.random() < .25 + .2 * power and not self.people.adapts:
                self.intent = CRUISE
            told = told or "Wir stören ihre Systeme."
        elif idea == RADIO:
            told = told or "Funkspruch gesendet."
            if self.random.random() < self.persuasion(power):
                return self.win(self.add(turn, "b", told), PEACE)
            told = f"{told} {refusal or self.refusal()}"
        elif idea == FEINT:
            caution, self.scanned = .3, self.scanned or power >= 2
            told = told or "Wir täuschen sie."
        else:
            told = told or "Das hat leider nichts bewirkt, Captain."
        if self.shields and not self.own_shield:
            self.shields = False
        return self.reply(self.add(turn, "b", told), caution)

    def refusal(self) -> str:
        name = self.people.name
        if self.people.adapts:
            return f"Die {name} antworten im Chor: Widerstand ist zwecklos."
        return self.random.choice((f"Die {name} denken nicht daran.", f"Die {name} antworten mit einem Lachen.",
                                   f"Die {name} nehmen keine Befehle von uns an."))

    def report(self) -> str:
        """Answer to a question about the battle; it takes no turn."""
        torpedoes = "einen Torpedo" if self.torpedoes == 1 else f"{self.torpedoes or 'keine'} Torpedos"
        return (f"Wir kämpfen gegen die {self.people.name}. Ihr Schiff heißt {self.name} und hat noch {self.foe} Prozent Energie. "
                f"Wir haben {self.own} Prozent Energie, {self.own_shield} Prozent Schilde und {torpedoes}.")

    def used_ideas(self, idea: str) -> int:
        before = self.used.get(idea, 0)
        self.used[idea] = before + 1
        return before

    def persuasion(self, power: float) -> float:
        """Chance that they give up the fight after a radio message."""
        if self.people.adapts:
            return 0
        return max(0, .04 * power + .35 * (1 - self.foe / FULL) ** 2 + .08 * self.peoples.relation(self.people) - .1 * self.people.proud)

    # Turn of the opponent, or an incident

    def reply(self, turn: Turn, caution: float = 1, evading: bool = False) -> Turn:
        self.turns += 1
        self.evading = evading
        self.jammed, self.retuned = max(0, self.jammed - 1), max(0, self.retuned - 1)
        if not self.shields:
            self.own_shield = min(FULL, self.own_shield + 8)
        self.respond(turn, caution)
        if self.over:
            return turn
        if self.people.adapts:
            if self.turns >= BORG_TURNS:
                return self.part(turn, f"Wir haben den {self.people.name} lange genug standgehalten und sind entkommen.")
            if self.foe < FULL:
                self.foe = min(FULL, self.foe + 9)
                self.add(turn, "m", "Ihr Schiff repariert sich selbst.")
        elif self.random.random() < self.people.changes and self.tuned:
            self.change_frequency()
            turn.told.append("Sie haben die Frequenz gewechselt.")
        self.plan()
        if self.intent == RETREAT:
            turn.always.append("Sie bereiten ihren Rückflug vor.")
        return turn

    def respond(self, turn: Turn, caution: float) -> Turn:
        """What the display has announced by the position of the wings, or an incident."""
        chance = self.random.random()
        if chance < .07:
            self.own = min(FULL, self.own + 12)
            return self.add(turn, "h", "Die Technik hat Hilfsenergie gefunden.")
        if chance < .12 and not self.people.adapts:
            self.foe = max(5, self.foe - 9)
            return self.add(turn, "d", f"An Bord der {self.name} ist etwas durchgebrannt. Das waren nicht wir.")
        if self.intent == RETREAT:
            return self.part(turn, f"Die {self.name} ist entkommen.")
        if self.intent == CRUISE:
            if self.kind.hides and not self.hidden and not self.damaged and self.random.random() < .5:
                self.hidden = True
                self.change_frequency()
                return self.add(turn, "c", f"Die {self.name} hat sich getarnt. Die Erfassung wird schlechter.")
            if self.tuned and not self.jammed and self.random.random() < .15:
                self.jammed = 3
                return self.add(turn, "j", "Sie stören unsere Erfassung.")
            return turn
        if self.random.random() < self.people.cunning:
            turn.told.append("Sie haben den Angriff nur vorgetäuscht.")
            return turn
        self.attacks += 1
        if self.random.random() > .9 * caution:
            return self.add(turn, "x", self.random.choice(("Ihr Schuss geht vorbei.", "Sie verfehlen uns ganz knapp.")))
        return self.struck(turn)

    def struck(self, turn: Turn) -> Turn:
        """They have hit us: the shields first, a small part always gets through."""
        heavy = self.random.random() < .35
        force = (self.between(30, 38) if heavy else self.between(19, 30)) * self.kind.force * (.95 + .15 * (self.mission - 1))
        if self.retuned:
            force *= min(.9, .3 + .2 * self.retunings) if self.people.adapts else .5
        shielded = self.shields
        leak = (.4 if self.place == ION_STORM else .2) + .2 * (self.people.adapts and not self.retuned)
        kept = min(self.own_shield, force * (1 - leak)) if shielded else 0
        self.own_shield = max(0, round(self.own_shield - kept))
        self.own = max(0, round(self.own - (force - kept)))
        self.shields = shielded and self.own_shield > 0
        code = ("k" if heavy else "g") if shielded else ("f" if heavy else "e")
        if self.lost:
            self.add(turn, code, "Volltreffer bei uns. Wir müssen uns zurückziehen, Captain.")
            self.peoples.met(self.people, 0, "Beim letzten Mal haben sie uns besiegt.")
            return self.add(turn, "l", f"Der Einsatz endet in Mission {self.mission} mit {self.points} Punkten. Noch einmal?")
        if not shielded:
            return self.add(turn, code, self.random.choice(
                ("Wir sind getroffen! Schilde hoch, Captain?", "Treffer bei uns. Der Kaffee ist auch hinüber.",
                 "Schaden an Deck drei. Das Reparaturteam ist unterwegs.")))
        self.add(turn, code, self.random.choice(("Treffer auf die Schilde.", "Die Schilde glühen, aber sie stehen.")
                                                if self.own_shield else ("Das war zu viel für die Schilde.",)))
        if self.own_shield:
            turn.always.append(f"Schilde bei {self.own_shield} Prozent.")
        else:
            self.add(turn, "z")
            turn.always.append("Die Schilde sind ausgefallen.")
        return turn

    def part(self, turn: Turn, told: str) -> Turn:
        """Both ships go their own ways; that is a success with fewer points."""
        self.escaped = True
        self.points += 25 * self.mission + self.own // 2 + (50 * self.mission if self.people.adapts else 0)
        self.peoples.met(self.people, 0 if self.people.adapts else 1, "Beim letzten Mal sind beide Schiffe entkommen.")
        self.add(turn, "o", told)
        turn.told.append(f"Mission {self.mission} überstanden, {self.points} Punkte. Bereit für die nächste Mission?")
        return turn

    # Plans of the opponent

    def plan(self) -> None:
        """What it does next; the display shows this before it happens."""
        if self.intent == RETREAT:
            return
        if self.may_flee() and self.random.random() < .3:
            self.intent = RETREAT
        else:
            self.intent = ATTACK if self.random.random() < self.zeal else CRUISE

    @property
    def zeal(self) -> float:
        return .85 if self.people.adapts else self.kind.zeal

    def may_flee(self) -> bool:
        return self.foe < 30 and not self.people.proud and not self.over

    def persuade_plan(self, wish: int) -> bool:
        """The language model may change the plan as long as the opponent keeps its usual zeal."""
        if self.over or wish == self.intent or self.intent == RETREAT:
            return False
        expected = self.zeal * (self.turns + 1)
        if (wish == ATTACK and self.attacks + 1 > expected + 1 or wish == CRUISE and self.attacks < expected - 1
                or wish == RETREAT and not self.may_flee() or wish not in (CRUISE, ATTACK, RETREAT)):
            return False
        self.intent = wish
        return True
