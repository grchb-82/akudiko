"""Fixed German sentences that send a message to somebody: "Sag Anna, das Essen ist fertig"."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import re

POLITE = r"(?:(?:bitte|mal|doch|kurz) )*"
START = re.compile(
    r"(?:(?:hey |okay )?(?:akudiko|computer),? )?" + POLITE + r"(?:"
    r"(?P<tell>sage?)|(?P<give>gib|gebe?)|(?P<pass>richte?)|"
    r"(?P<can>(?:kannst|könntest|würdest) du)|(?:schicke? |sende )?(?:eine )?(?P<note>nachricht) (?:an|für)) " + POLITE, re.IGNORECASE)
ARTICLE = re.compile(r"(?:der|dem|den|die|unserer|unserem|meiner|meinem) ", re.IGNORECASE)
# What stands between the name and the message, depending on the beginning.
NOTICE = r"(?:sofort |gleich )?bescheid"
AFTER = {kind: re.compile(rf"[,:]?(?: (?:bitte|mal|doch|kurz)\b)*[,:]? ?{words}[,:]? ?(?P<text>.*)", re.IGNORECASE | re.DOTALL) for kind, words in {
    "tell": rf"(?:{NOTICE}\b)?", "give": rf"{NOTICE}\b", "pass": r"(?:folgendes )?aus\b", "note": "",
    "can": rf"(?:ausrichten|(?:{NOTICE} )?(?:sagen|geben))\b"}.items()}
THAT = re.compile(r"dass ", re.IGNORECASE)
# "Sag Anna Bescheid, wenn die Wäsche fertig ist" is no message yet.
LATER = re.compile(r"(?:wenn|sobald|falls|um \d|in \d|morgen|später)\b", re.IGNORECASE)
# Somebody else has to be spoken to than in the sentence, which only the language model can do.
INDIRECT = re.compile(r"(?:(?:er|sie) (?:soll|sollte|möchte|möge|kann|muss|darf)|ob|wann|warum|wie|wo|was|wer)\b", re.IGNORECASE)
OTHERS = re.compile(r"\b(?:ich|mich|mir|mein\w*|er|sie|ihn|ihm|ihr\w*|seine?\w*)\b", re.IGNORECASE)
LONGEST_NAME = 3        # words


@dataclass(frozen=True)
class MessageOrder:
    person: str
    text: str
    reported: bool = False      # "dass das Essen fertig ist" instead of "Das Essen ist fertig"
    indirect: bool = False      # better worded by the language model


def message_order(text: str, person: Callable[[str], str | None]) -> MessageOrder | None:
    """Person and message; "person" finds a known name. None if it is no such sentence."""
    sentence = " ".join(text.split())
    if not (start := START.match(sentence)):
        return None
    rest = sentence[start.end():]
    if article := ARTICLE.match(rest):
        rest = rest[article.end():]
    names = list(re.finditer(r"[\w-]+", rest))[:LONGEST_NAME]
    for last in reversed(names):
        name = rest[:last.end()]
        if (known := person(name)) and (after := AFTER[start.lastgroup].fullmatch(rest[last.end():])):
            return order(known, after["text"].strip(" ,:"), called="bescheid" in after[0].casefold())
    return None


def order(person: str, text: str, called: bool) -> MessageOrder | None:
    reported = bool(THAT.match(text))
    content = text[5:].strip() if reported else text
    if not content or called and LATER.match(content):
        return None
    indirect = bool(OTHERS.search(content) if reported else INDIRECT.match(content) and not content.endswith("?"))
    return MessageOrder(person, content, reported, indirect)
