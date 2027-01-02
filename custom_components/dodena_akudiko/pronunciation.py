"""How words are written for the voice: "Captain" becomes "Käpten".

A German voice reads foreign words by German rules. The list stands in the options of the speech assistant,
one word or name per row, and changes only what is spoken on the devices, never what a display shows.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from functools import lru_cache
import re

from .const import PRONUNCIATION_OPTION
from .policy import Denied

DEFAULT = ("Captain = Käpten", "Orange Line = Orrindsch Lein", "Green Line = Green Lein", "Nouvelle édition = Nuwell Edission")
MOST, LONGEST = 200, 80           # rows, letters of one side
MOST_WORDS = 5                    # words of a name; more of them cannot be kept together while an answer is being written


def rows(options: Mapping) -> tuple[str, ...]:
    return tuple(options.get(PRONUNCIATION_OPTION, DEFAULT))


def checked(entries: Iterable[str]) -> list[str]:
    """The rows as they are stored."""
    found = {}
    for entry in entries:
        written, equals, spoken = (part.strip() for part in " ".join(entry.split()).partition("="))
        if not (written or spoken):
            continue
        if not equals or not written or not spoken or max(len(written), len(spoken)) > LONGEST or len(written.split()) > MOST_WORDS:
            raise Denied("pronunciation")
        found[written.casefold()] = f"{written} = {spoken}"
    if len(found) > MOST:
        raise Denied("pronunciation")
    return list(found.values())


class Pronunciation:
    def __init__(self, entries: Iterable[str]):
        self.words = {written.casefold(): spoken for written, _, spoken in (entry.partition(" = ") for entry in entries)}
        # The longest name first: "Orange Line" before "Orange". "Captains" is the captain as well.
        names = "|".join(re.escape(name) for name in sorted(self.words, key=len, reverse=True))
        self.pattern = re.compile(rf"(?<!\w)(?P<name>{names})(?P<end>s?)(?!\w)", re.IGNORECASE) if names else None

    def __call__(self, text: str) -> str:
        if not self.pattern or not text:
            return text
        return self.pattern.sub(lambda match: f"{self.words.get(match['name'].casefold(), match['name'])}{match['end']}", text)

    def cut(self, text: str, end: int) -> int:
        """The place to divide a text without tearing a name apart."""
        if self.pattern:
            for match in self.pattern.finditer(text):
                if match.start() < end < match.end():
                    return match.start()
        return end


@lru_cache(maxsize=4)
def pronunciation(entries: tuple[str, ...]) -> Pronunciation:
    """Made only once for a list."""
    return Pronunciation(entries)
