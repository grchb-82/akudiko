"""Answers to the children about their vocabulary, without the language model.

MATHEMARCH says which cards are open today, which subject a book belongs to and how long a card takes.
"""
from __future__ import annotations

from dataclasses import replace
import re
import time

from homeassistant.util import dt as dt_util

from ..places import most_alike, plain as simple
from ..scope import akin
from .values import amount, listing, plain, same_name, spoken_day, words
from .vocabulary_questions import (DONE, LANGUAGES, LAST, LEARNED, LENGTH, NEXT, OPEN, PACE, PAST, STUDY, UNABLE, Asked, follow_up,
                                   vocabulary_question)

FOR_WHOM = "Für wen?"
KEPT = 60.0              # seconds for "Und in Französisch?" and for the answer to "Für wen?"
MOST = 3                 # books in one answer
NOT_TOMORROW = "Was morgen dran ist, legt MATHEMARCH erst morgen früh fest."
NOT_BEFORE = "Gelernte Vokabeln kenne ich nur von heute."
NO_TEST = "Vokabeln abfragen kann ich nicht. Das geht nur in phase6."


def cards(number: int) -> str:
    return "eine Vokabel" if number == 1 else f"{number} Vokabeln"


class VocabularyTalk:
    def __init__(self, mathemarch):
        self.source = mathemarch
        self.m, self.c = mathemarch.m, mathemarch.c
        self.clock = time.monotonic
        self.last: dict[str, tuple[Asked, list[str], float]] = {}        # device -> question, children and time
        self.waiting: dict[str, tuple[Asked, float]] = {}                # device -> question that lacks the child

    async def answer(self, pod: str, text: str) -> str | None:
        """Answer in a sentence, or None if the sentence is about something else."""
        waiting, until = self.waiting.pop(pod, (None, 0.0))
        before, children, at = self.last.pop(pod, (None, [], 0.0))
        fresh = before is not None and self.clock() - at <= KEPT
        asked = self.without_name(vocabulary_question(text))
        if asked is None and waiting and self.clock() < until and self.m.talk.answers.get(pod) == FOR_WHOM:
            named = self.named(words(text))
            return await self.tell(pod, waiting, named) if named else None
        if asked is None and fresh:
            asked = self.without_name(follow_up(text, before))
            # A word that is neither a child nor a part of a title belongs to something else.
            if asked and asked.words and not self.named(asked.words) and not any(self.books(child, asked) for child in self.source.names()):
                return None
            if asked and not self.named(asked.words) and not asked.myself:
                return await self.tell(pod, asked, children)
        if asked is None or not self.source.names():
            return None
        self.c.verify_origin(pod)
        if asked.person and asked.person != asked.titled and not self.named([asked.person]) and not any(self.books(child, asked) for child in self.source.names()):
            return f"Für {plain(asked.person).title()} kennt MATHEMARCH keine Vokabeln."
        if not any(self.books(child, asked) for child in self.source.names()):
            # Words that are no part of any title only got in between, unless a number shows that a book was named.
            asked = replace(asked, words=tuple(word for word in asked.words if word == asked.titled or self.named([word]) or asked.titled and any(
                self.books(child, Asked(OPEN, words=(word,))) for child in self.source.names())))
        found = self.children(pod, asked)
        if found is None:
            self.waiting[pod] = asked, self.clock() + KEPT
            return FOR_WHOM
        return await self.tell(pod, asked, found)

    # Who is meant

    def named(self, spoken) -> list[str]:
        """Children whose first name was said, also if it was slightly misheard."""
        first = {plain(child).split()[0].casefold(): child for child in self.source.names() if plain(child)}
        found = []
        for word in spoken:
            name = word if word in first else word.removesuffix("s") if word.removesuffix("s") in first else most_alike(word, first)
            if name and first[name] not in found:
                found.append(first[name])
        return found

    def children(self, pod: str, asked: Asked) -> list[str] | None:
        """Children of a question; None if somebody has to say who is meant."""
        if found := self.named(asked.words):
            return found
        known = self.source.names()
        label = self.m.crew.closest(pod)
        if label:
            person = (self.m.presence.person_name(label) or label).split()[0]
            if own := [child for child in known if same_name(person, child)]:
                return own
        elif room := [child for child in known if plain(child).split()[0].casefold() in simple(self.room(pod)).replace("-", " ").split()]:
            return room
        if asked.myself and len(known) > 1:
            return None
        having = [child for child in known if self.books(child, asked)] if self.narrowed(asked) else known
        # Nobody near a device and several children with such a book: only they know who is asking.
        return None if self.narrowed(asked) and len(having) > 1 and label is None else having or known

    def room(self, pod: str) -> str:
        return self.c.surroundings(pod)[0] or ""

    def without_name(self, asked: Asked | None) -> Asked | None:
        """A number after the name of a child belongs to no title."""
        return replace(asked, number="", titled="") if asked and asked.titled and self.named([asked.titled]) else asked

    # Which book is meant

    def narrowed(self, asked: Asked) -> bool:
        return bool(asked.subject or self.title_words(asked))

    def title_words(self, asked: Asked) -> list[str]:
        """Words that are no child, for example "headlight"."""
        return [word for word in asked.words if len(word) > 3 and not self.named([word])]

    def books(self, child: str, asked: Asked) -> list[dict]:
        """Books of a child that a question is about."""
        found = []
        for book in self.source.vocabulary(child).books:
            title = simple(f"{book['subject']} {book['title']}").replace("-", " ").split()
            if asked.subject and not any(word in title for word in LANGUAGES.get(asked.subject, (asked.subject,))):
                continue
            if asked.number and asked.number not in title:
                continue
            if not all(any(akin(word, part) for part in title) for word in self.title_words(asked)):
                continue
            found.append(book)
        return found

    # What is told

    async def tell(self, pod: str, asked: Asked, children: list[str]) -> str:
        self.last[pod] = asked, children, self.clock()
        fixed = {NEXT: NOT_TOMORROW, PAST: NOT_BEFORE, UNABLE: NO_TEST}.get(asked.topic)
        if fixed:
            return fixed
        if asked.topic == STUDY:
            return " ".join([await self.source.study(pod, child) or "" for child in children]).strip()
        answers = list(dict.fromkeys(self.of_child(child, asked) for child in children))
        if asked.yes_no and (agreed := self.agreed(children, asked)) is not None:
            answers.insert(0, "Ja." if agreed else "Nein.")
        ages = [self.source.vocabulary(child) for child in children]
        # How old the numbers are is only of interest for what changes during the day.
        age = self.source.as_of(ages) if asked.topic in (OPEN, DONE, LENGTH) else None
        return " ".join([*answers, *([age] if age else [])])

    def agreed(self, children: list[str], asked: Asked) -> bool | None:
        """Whether the answer is yes; None if that is not known."""
        open_cards = False
        for child in children:
            known = self.source.vocabulary(child)
            titles = {plain(book["title"], 40) for book in self.books(child, asked)} if self.narrowed(asked) else None
            if titles == set() or known.complete is not True or not known.ready and not known.cards:
                return None
            open_cards |= any(titles is None or title in titles for title, _, _ in known.collections)
        return open_cards == (asked.topic == OPEN)

    def of_child(self, child: str, asked: Asked) -> str:
        first, known = plain(child).split()[0], self.source.vocabulary(child)
        if known.complete is None and not known.cards:
            return self.source.nothing_known(first)
        if known.complete is False and not known.cards:
            return f"Die Vokabeln von {first} kann ich gerade nicht vollständig abfragen."
        if not self.narrowed(asked):
            return self.whole(first, known, asked)
        chosen, label = self.books(child, asked), self.label(asked)
        if not chosen:
            others = [book["title"] for book in self.books(child, Asked(OPEN, asked.subject))] if asked.subject or asked.titled else []
            hint = f" Es gibt {listing([plain(title, 40) for title in others[:MOST]])}." if others else ""
            return f"{first}, ein Buch {label} finde ich nicht.{hint}"
        titles = {book["title"] for book in chosen}
        if asked.topic == PACE:
            return self.pace(first, chosen, asked.today, label)
        if asked.topic in (LEARNED, LAST):
            return self.practice(first, chosen, asked.topic, f" in {label}")
        rows = [row for row in known.collections if row[0] in {plain(title, 40) for title in titles}]
        number, minutes = sum(row[1] for row in rows), sum(row[2] for row in rows)
        if number:
            return f"{first}, in {label} {'ist' if number == 1 else 'sind'} noch {cards(number)} offen{self.about(minutes)}."
        if not known.ready:
            return self.source.not_ready(first, known)
        learned = any(book["learned_today"] for book in chosen)
        return f"{first}, in {label} ist {'für heute alles geschafft' if learned else 'heute nichts eingeteilt'}."

    def whole(self, first: str, known, asked: Asked) -> str:
        """All books of a child."""
        if asked.topic == PACE:
            return self.pace(first, known.books, asked.today, "")
        if asked.topic in (LEARNED, LAST):
            return self.practice(first, known.books, asked.topic, "")
        if not known.cards and not known.ready:
            return self.source.not_ready(first, known)
        if asked.topic == LENGTH and known.cards:
            return f"{first} braucht noch etwa {amount(max(1, known.minutes), 'min', 0)} für {cards(known.cards)}."
        return known.sentence(first) if known.cards else f"Bei {first} sind heute keine Vokabeln mehr offen."

    @staticmethod
    def about(minutes: int) -> str:
        return f", etwa {amount(minutes, 'min', 0)}" if minutes else ""

    def label(self, asked: Asked) -> str:
        return asked.label or " ".join([*(word.title() for word in self.title_words(asked)), *([asked.number] if asked.number else [])])

    @staticmethod
    def practice(first: str, books: list[dict], topic: str, where: str) -> str:
        if topic == LAST:
            days = [day for book in books if (day := dt_util.parse_date(str(book["last_practiced"] or "")))]
            return f"{first} hat{where} zuletzt {spoken_day(max(days))} Vokabeln gelernt." if days else f"Dazu ist für {first} nichts aufgezeichnet."
        learned, seconds = sum(book["learned_today"] for book in books), sum(book["seconds_today"] for book in books)
        if not learned:
            return f"{first} hat heute{where} noch keine Vokabeln gelernt."
        minutes = max(1, round(seconds / 60))
        return f"{first} hat heute{where} {cards(learned)} gelernt{f', in {amount(minutes, "min", 0)}' if seconds else ''}."

    @staticmethod
    def pace(first: str, books: list[dict], today: bool, label: str) -> str:
        """Measured by phase6: today, or the mean of the last two weeks."""
        if today:
            learned, seconds = sum(book["learned_today"] for book in books), sum(book["seconds_today"] for book in books)
            return (f"{first} hat heute im Schnitt {amount(seconds / learned, None, 0)} Sekunden pro Vokabel gebraucht." if learned and seconds
                    else f"{first} hat heute noch keine Vokabeln gelernt.")
        known = [(book["title"], book["seconds_per_card"]) for book in books if book["seconds_per_card"]]
        if not known:
            return f"{first} hat in den letzten zwei Wochen{f' in {label}' if label else ''} zu wenig gelernt, um das zu sagen."
        if len(known) == 1:
            return f"{first} braucht im Schnitt {amount(known[0][1], None, 0)} Sekunden pro Vokabel in {label or plain(known[0][0], 40)}."
        rows = [f"{re.sub(r' +', ' ', plain(title, 40))}: {amount(seconds, None, 0)} Sekunden." for title, seconds in known[:MOST]]
        return " ".join([f"So lange braucht {first} im Schnitt pro Vokabel.", *rows])
