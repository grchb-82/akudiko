"""Peoples of the battle: some are well known, the others are invented and then remembered. Pure logic."""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from random import Random
import re

from .battle_blueprint import valid

MOST_INVENTED = 20
HOSTILE, NEUTRAL, ALLIED = -2, 0, 2                # bounds and middle of a relationship
NEW_SHARE = .4                                     # share of new ones as soon as several peoples were invented
BORG_MISSION, BORG_SHARE = 3, .1
FIGHTER, CRUISER, RAIDER, SCOUT = range(4)         # as in KINDS of battle_rules.py
COLORS = 8                                         # of the weapons, see battle_effects.h of the firmware
FREE_COLORS = (3, 4, 5, 6, 7)                      # orange and red are ours, the first three have an owner
# How a ship is drawn, see battle_fleet.h of the firmware
DICE, CYLINDER, PYRAMID, DOUBLE_PYRAMID, PRISM, WEDGE, CRESCENT, HUMMINGBIRD, SWALLOW, CRANE, OWL, BLUEPRINT = range(12)
NAME = re.compile(r"[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß' -]{1,11}")


@dataclass(frozen=True)
class People:
    name: str
    traits: str                                    # for the language model
    ships: tuple[tuple[int, int], ...]             # (drawing, kind)
    color: int
    sound: int = FIGHTER                           # kind whose sounds it uses
    cunning: float = .15                           # share of its attacks that are only pretended
    changes: float = .25                           # share of the turns in which it changes its frequency
    proud: bool = False                            # never flees and is hard to persuade
    adapts: bool = False                           # gets used to our weapons and repairs itself
    calls: tuple[str, ...] = ()                    # radio messages at the beginning
    blueprint: str = ""                            # see battle_blueprint.py
    weakness: str = "Antrieb"
    invented: bool = False
    past: str = ""                                 # what has happened with it the last time

    @property
    def spoken(self) -> str:
        """Pattern for the name and its forms, for example "klingonisch"; only the known names have a common stem."""
        if self.invented:
            return rf"\b{re.escape(self.name)}\b"
        return rf"\b{re.sub('(en|er)$', '', self.name)}\w*".replace("Card", "[CK]ard")


KNOWN = (
    People("Klingonen", "stolze Krieger, laut, ehrenhaft, kämpfen lieber als sie reden", ((WEDGE, RAIDER), (WEDGE, CRUISER)), 0, RAIDER,
           cunning=.05, changes=.1, proud=True, weakness="Seitenklingen",
           calls=("Heute ist ein guter Tag für einen Kampf!", "Zeigt uns, ob ihr Ehre habt!")),
    People("Romulaner", "geheimnisvoll, höflich, listig, tarnen sich", ((CRESCENT, SCOUT),), 1, SCOUT, cunning=.35, weakness="Tarngerät",
           calls=("Ihr seid in unserem Raum. Wie bedauerlich.", "Wir haben euch schon lange beobachtet.")),
    People("Borg", "ein Kollektiv ohne Gefühle, spricht im Chor, passt sich jeder Waffe an",
           ((CYLINDER, CRUISER), (PYRAMID, CRUISER), (DOUBLE_PYRAMID, CRUISER), (PRISM, CRUISER)), 2, CRUISER,
           cunning=0, changes=0, proud=True, adapts=True, weakness="Verteiler",
           calls=("Widerstand ist zwecklos.", "Eure Technik wird übernommen.")),
    People("Ferengi", "gierige Händler, feilschen um alles, fliehen gern", ((DICE, FIGHTER), (DICE, CRUISER)), 4, cunning=.4,
           weakness="Laderaum", calls=("Wir machen euch ein Angebot. Ein schlechtes.", "Zahlt Zoll, oder wir schießen!")),
    People("Cardassianer", "streng, ordentlich, misstrauisch, lieben Formulare", ((DICE, RAIDER), (DICE, CRUISER)), 5, cunning=.2,
           weakness="Heckgenerator", calls=("Eure Papiere sind nicht in Ordnung.", "Dieser Sektor ist gesperrt.")),
    People("Aviri", "schnelle Maschinenwesen mit beweglichen Tragflächen, neugierig und verspielt",
           ((HUMMINGBIRD, FIGHTER), (SWALLOW, SCOUT), (CRANE, RAIDER), (OWL, CRUISER)), 3, weakness="Flügelgelenk",
           calls=("Fangt uns, wenn ihr könnt!", "Unsere Tragflächen sind ausgefahren.")),
)
SYLLABLES = ("Ve", "Lo", "Tha", "Mi", "Zor", "Ne", "Ka", "Ulu", "Shi", "Bra"), ("ra", "li", "no", "ve", "ku", "sha"), ("ner", "ri", "ten", "xe", "mar")
CHARACTERS = ("sammeln seltene Geräusche und sind leicht beleidigt", "halten sich für die besten Köche der Galaxis",
              "sprechen nur in Reimen und schießen erstaunlich genau", "sind sehr vorsichtig und zählen immer nach",
              "nehmen jede Herausforderung an, auch beim Schach")


class Peoples:
    """All peoples of a household and how they get along with it."""

    def __init__(self, data: dict | None = None):
        data = data if isinstance(data, dict) else {}
        self.relations = {str(name): bounded(value) for name, value in dict(data.get("relations") or {}).items()}
        self.invented: list[People] = []
        for row in data.get("peoples") or []:
            try:
                self.invented.append(People(**{**row, "ships": tuple(map(tuple, row["ships"])), "calls": tuple(row["calls"]),
                                               "blueprint": row["blueprint"] if valid(row["blueprint"]) else ""}))
            except (KeyError, TypeError):
                continue                           # written by another version

    def stored(self) -> dict:
        return {"relations": self.relations, "peoples": [asdict(people) for people in self.invented]}

    def relation(self, people: People) -> int:
        return self.relations.get(people.name, HOSTILE // 2 if people.proud else NEUTRAL)

    def get(self, name: str) -> People | None:
        return next((people for people in (*KNOWN, *self.invented) if people.name.casefold() == name.casefold()), None)

    def remember(self, people: People) -> People:
        """A new people; an old one with the same name stays as it is."""
        if known := self.get(people.name):
            return known
        self.invented = [*self.invented, people][-MOST_INVENTED:]
        return people

    def met(self, people: People, change: int, past: str) -> None:
        """What has happened has consequences the next time."""
        self.relations[people.name] = bounded(self.relation(people) + change)
        self.invented = [replace(other, past=past) if other.name == people.name else other for other in self.invented]

    def ally(self, random: Random) -> People | None:
        friends = [people for people in (*KNOWN, *self.invented) if self.relation(people) >= ALLIED]
        return random.choice(friends) if friends else None

    def others_in(self, text: str, people: People) -> bool:
        """Whether a text names a people that has nothing to do with this mission."""
        return any(re.search(other.spoken, text, re.IGNORECASE) for other in (*KNOWN, *self.invented) if other.name != people.name)

    def next(self, random: Random, mission: int, before: str) -> People | None:
        """Opponent of a mission, or None if a new people shall be invented."""
        if mission >= BORG_MISSION and random.random() < BORG_SHARE and before != "Borg":
            return self.get("Borg")
        def suits(people):
            return people.name != before and not people.adapts and self.relation(people) < ALLIED
        known, invented = list(filter(suits, KNOWN)), list(filter(suits, self.invented))
        if random.random() < .5 and known:
            return random.choice(known)
        return random.choice(invented) if len(invented) >= 3 and random.random() > NEW_SHARE else None


def bounded(relation) -> int:
    return max(HOSTILE, min(ALLIED, int(relation)))


def by_dice(random: Random) -> People:
    """A new people without the help of the language model."""
    kind = random.randrange(4)
    return People("".join(map(random.choice, SYLLABLES)), random.choice(CHARACTERS), ((DICE, kind),), random.choice(FREE_COLORS),
                  cunning=round(random.uniform(.05, .4), 2), changes=round(random.uniform(.1, .5), 2),
                  weakness=random.choice(("Antrieb", "Kühlsystem", "Sensormast", "Reaktor")), invented=True)


def valid_name(text) -> str:
    """A name that the display can show, or nothing."""
    name = " ".join(str(text or "").split())
    return name if NAME.fullmatch(name) else ""
