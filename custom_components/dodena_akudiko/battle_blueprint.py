"""Ships that the language model has designed: checked, joined together and packed for the display. Pure logic.

A ship lies along x, from the bow at -100 to the stern at 100; y points to the side and z upwards.
Every part becomes eight signs, see battle_blueprint.h of the firmware.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
import re

FORMS = ("rumpf", "kasten", "rohr", "flügel", "stachel", "scheibe", "kuppel")
WING = FORMS.index("flügel")
PAIR, WEAK, ENGINE = 1, 2, 4
MOST_PARTS, FEWEST_PARTS = 20, 3
MOST_DRAWN = 18                                    # a pair counts twice; more would be too slow for the display
SIGNS = "0123456789abcdefghijklmnopqrstuvwxyz"
LAST = len(SIGNS) - 1
SMALLEST, LARGEST = 3, 100                         # sizes
DESCRIPTION = (
    "Antworte nur mit einer JSON-Liste aus 8 bis 18 Teilen, ohne weiteren Text. Jedes Teil ist eine Liste: "
    "[form, x, y, z, laenge, breite, hoehe, merkmale]. form ist " + ", ".join(FORMS) + ". x geht von -100 (Bug) bis 100 (Heck), "
    "y von 0 (Mitte) bis 100 (außen), z von -60 (unten) bis 60 (oben). laenge, breite und hoehe liegen zwischen 3 und 100. "
    "merkmale ist ein Text mit keinem, einem oder mehreren dieser Wörter: paar (links und rechts), antrieb (leuchtet hinten), "
    "schwach (die Schwachstelle, genau einmal). Das erste Teil ist der rumpf. Ein Flügel beginnt bei y und reicht um seine breite nach außen. "
    "Alle Teile berühren sich. Entwirf eine eigene Form, kein Schiff aus einem Film oder einer Serie. "
    'Beispiel für zwei Teile: [["rumpf",0,0,0,140,30,24,""],["flügel",10,14,0,50,60,5,"paar schwach"]]')


@dataclass
class Part:
    form: int
    x: float
    y: float
    z: float
    length: float
    width: float
    height: float
    marks: int

    def box(self) -> tuple[tuple[float, float], ...]:
        """Space of the part on the right-hand side."""
        half = self.width / 2
        across = (self.y, self.y + self.width) if self.form == WING else (self.y - half, self.y + half)
        return (self.x - self.length / 2, self.x + self.length / 2), across, (self.z - self.height / 2, self.z + self.height / 2)

    def gap(self, other: Part) -> tuple[float, ...]:
        """How far it has to move along every axis until it touches the other one."""
        return tuple(theirs[0] - ours[1] if ours[1] < theirs[0] else theirs[1] - ours[0] if ours[0] > theirs[1] else 0.0
                     for ours, theirs in zip(self.box(), other.box()))


def number(value, low: float, high: float, usual: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return usual
    return max(low, min(high, float(value)))


def rows(text: str | None) -> list[list]:
    """The complete parts of an answer, even if its end is missing."""
    found = []
    for row in re.findall(r"\[[^\[\]]*\]", text or ""):
        try:
            found.append(json.loads(row))
        except ValueError:
            continue
    return found


def read_part(row) -> Part | None:
    if not isinstance(row, list) or len(row) < 7 or (
            form := str(row[0]).strip().casefold().replace("fluegel", "flügel")) not in FORMS:
        return None
    x, y, z, length, width, height = row[1:7]
    features = str(row[7]).casefold() if len(row) > 7 else ""
    marks = sum(mark for name, mark in (("paar", PAIR), ("schwach", WEAK), ("antrieb", ENGINE)) if name in features)
    side = number(y, -100, 100, 0)
    part = Part(FORMS.index(form), number(x, -100, 100, 0), abs(side) if marks & PAIR else side, number(z, -60, 60, 0),
                *(number(value, SMALLEST, LARGEST, 15) for value in (length, width, height)), marks)
    if part.form == WING:                          # a single wing would look like a mistake
        part.y, part.marks, part.height = abs(side), marks | PAIR, min(part.height, 12)
    return part


def packed(answer: str | None) -> str:
    """Signs for the display, or nothing if the answer contains no ship."""
    parts = [part for part in map(read_part, rows(answer)) if part][:MOST_PARTS]
    hull = next((part for part in parts if part.form == 0), None)
    if hull is None or len(parts) < FEWEST_PARTS:
        return ""
    hull.y, hull.marks = 0.0, hull.marks & ~PAIR
    joined = [hull]
    for part in parts:
        if part is not hull:
            if sum(1 + bool(other.marks & PAIR) for other in (*joined, part)) > MOST_DRAWN:
                break
            join(part, joined)
    weak = next((part for part in joined if part.marks & WEAK), joined[-1])
    for part in joined:                            # exactly one weak spot
        part.marks = part.marks | WEAK if part is weak else part.marks & ~WEAK
    return "".join(map(signs, joined))


def join(part: Part, joined: list[Part]) -> None:
    """Move a part that floats in space to its nearest neighbour."""
    move = min((part.gap(other) for other in joined), key=lambda gap: sum(value * value for value in gap))
    # A little into the neighbour, so that rounding leaves no slit.
    part.x, part.y, part.z = (at + way + math.copysign(3, way) if way else at for at, way in zip((part.x, part.y, part.z), move))
    joined.append(part)


def signs(part: Part) -> str:
    def sign(value: float, low: float, high: float) -> str:
        return SIGNS[round((max(low, min(high, value)) - low) / (high - low) * LAST)]
    return (SIGNS[part.form] + "".join(sign(value, -100, 100) for value in (part.x, part.y, part.z))
            + "".join(sign(value, SMALLEST, LARGEST) for value in (part.length, part.width, part.height)) + SIGNS[part.marks])


def valid(text) -> bool:
    """Whether a stored text is a ship."""
    return (isinstance(text, str) and FEWEST_PARTS * 8 <= len(text) <= MOST_PARTS * 8 and len(text) % 8 == 0
            and set(text) <= set(SIGNS) and all(SIGNS.index(form) < len(FORMS) for form in text[::8]))
