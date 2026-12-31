"""School subjects that a child does not attend, as entered in DODENA MATHEMARCH 1.0.1 or later.

A school lists homework for the whole class. Both integrations compare subjects without case, spaces
and punctuation, so "EV.RELIGION" is the same as "ev. Religion".
"""
from collections.abc import Iterable
import re

SHORT = {
    **dict.fromkeys(("ev", "evang", "evangelische", "evangelischer"), "evangelisch"),
    **dict.fromkeys(("kath", "katholische", "katholischer"), "katholisch"),
    **dict.fromkeys(("rel", "reli"), "religion"),
}


def subject_key(subject: str) -> frozenset[str]:
    return frozenset(SHORT.get(word, word) for word in re.findall(r"[^\W_]+", subject.casefold()))


def untaken(subject: str, subjects: Iterable[str]) -> bool:
    """Whether a homework belongs to one of the subjects that the child does not attend."""
    key = subject_key(subject)
    return bool(key) and key in map(subject_key, subjects)
