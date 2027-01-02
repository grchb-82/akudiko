"""Contents of a page on the display, in the format described in sources.h of the firmware."""
from __future__ import annotations

from dataclasses import dataclass
import re

MOST_CARDS = 8
LONGEST = 30          # letters of a field; the display shortens further


@dataclass(frozen=True)
class Card:
    heading: str
    value: str = ""
    unit: str = ""
    note: str = ""
    percent: float | None = None
    lines: tuple[tuple[str, str], ...] = ()       # left and right part, at most two


@dataclass(frozen=True)
class Page:
    cards: tuple[Card, ...]
    room: str | None = None                       # room that the button "REINIGEN" cleans
    modes: tuple[str, ...] = ()                   # to be chosen with the button "MODUS"
    mode: int = -1                                # the one that applies now

    def text(self, private: bool = False) -> str:
        """One text for the device. "private" keeps the values there only for a short time."""
        if not self.cards:
            return message("Keine Daten")
        head = "clean" if self.room else f"modes:{self.mode}:{','.join(field(mode) for mode in self.modes)}" if self.modes else ""
        return "|".join((f"{'*' if private else ''}{head}", *(encoded(card) for card in self.cards[:MOST_CARDS])))


def message(text: str) -> str:
    """Words instead of values."""
    return f"!{field(text)}"


def field(text: object) -> str:
    return re.sub(r"[|;\s]+", " ", str(text)).strip()[:LONGEST].strip()


def encoded(card: Card) -> str:
    lines = [*card.lines, ("", ""), ("", "")][:2]
    percent = "" if card.percent is None else str(max(0, min(100, round(card.percent))))
    return ";".join((field(card.heading), field(card.note), field(card.value), field(card.unit), percent,
                     *(field(part) for line in lines for part in line)))


def several(names: list[str]) -> str:
    """The first name and how many others there are."""
    return f"{names[0]} +{len(names) - 1}" if len(names) > 1 else "".join(names)
