"""Spoken authorization: first name, three words of the spelling alphabet and three digits.

The code is an addition to the beacon, not a replacement: it counts only for the
person whose beacon is closest to the asked device. It never reaches the language
model, the voice log or the history of the talk.
"""
from __future__ import annotations

from collections import defaultdict
from difflib import SequenceMatcher
import hashlib
import hmac
import re
import secrets
import time

from . import voice_log
from .const import DENIED, PERSONS_OPTION
from .crew import CAPTAIN, FIRST_OFFICER, NO_BEACON
from .refusal import REQUIRED, Refusal
from .sentences import only_called, only_question, well_heard, words
from .talk import ends

ACCEPTED = "Autorisierung akzeptiert."
NO_CODE = Refusal("Für dich ist in AKUDIKO noch kein Autorisierungscode festgelegt.", "KEIN CODE")
NO_PERSON = Refusal("Zu diesem Beacon ist in Home Assistant keine Person hinterlegt.", "KEINE PERSON")
FOREIGN = Refusal("Das ist ein fremdes Privatquartier.", "PRIVATQUARTIER")
VALID = 300.0             # seconds
QUESTION_KEPT = 60.0      # seconds in which the code answers the question before it
AGAIN = 30.0              # seconds after a wrong code in which the next sentence is one again
ATTEMPTS, LOCKED = 5, 120.0
# Reasons for the voice log. They never contain anything that was said, because it may be a part of the code.
OFTEN = "nach mehreren Fehlversuchen für kurze Zeit gesperrt"
NOBODY = "der nächste Beacon gehört zu keiner Person"
NOT_SET = "für die Person des nächsten Beacons ist kein Code festgelegt"
INCOMPLETE = "nicht vollständig verstanden, erwartet werden Vorname, drei Buchstabierwörter und zuletzt drei einzelne Ziffern"
OTHER_NAME = "der Vorname gehört nicht zur Person des nächsten Beacons"
WRONG = "Buchstabierwörter oder Ziffern stimmen nicht"
ALPHABET = {word: words[0] for words in (
    ("alpha", "alfa"), ("bravo",), ("charlie", "charly", "scharlie"), ("delta",), ("echo",), ("foxtrott", "foxtrot"),
    ("golf",), ("hotel",), ("india", "indien"), ("juliett", "juliet", "juliette"), ("kilo",), ("lima",),
    ("mike", "maik"), ("november",), ("oscar", "oskar"), ("papa",), ("quebec", "kebec"), ("romeo",), ("sierra",),
    ("tango",), ("uniform",), ("victor", "viktor"), ("whiskey", "whisky"), ("xray",), ("yankee",), ("zulu",),
) for word in words}
DIGITS = {word: str(number) for number, words in enumerate((
    ("null",), ("eins",), ("zwei", "zwo"), ("drei",), ("vier",), ("fünf",), ("sechs",), ("sieben",), ("acht",),
    ("neun",))) for word in words}
ALIKE, AHEAD = 0.7, 0.1   # similarity of a misheard spelling word, and its distance to the second best one
# What stands before this word in a sentence is a command that the code belongs to.
ANNOUNCED = re.compile(r"\b(?:auth?orisier(?:ung(?:scode)?|en?|t)|code)\b", re.IGNORECASE)
INTRODUCTION = {"hey", "computer", "akudiko", "bitte", "autorisierung", "autorisierungscode", "autorisiere", "autorisieren", "autorisiert", "code",
                "authorisierung", "authorisiere", "authorisieren", "authorisiert"}
# What is said after the code does not belong to it.
AFTERWARDS = {"stopp", "stop", "ende", "fertig", "danke", "bitte"}
LONGEST_SENTENCE = 8   # words and digits of a name and a code
FEWEST = 4         # words of a sentence that begins with "Autorisierung" and is taken for a code, whatever follows


def single(word: str) -> str:
    """A word without double letters, which the speech recognition writes as it likes."""
    return re.sub(r"(\w)\1+", r"\1", word)


LONGEST = 50       # letters of words that were written together
LONGEST_CODE = 30  # letters of three spelling words
CLEARLY = 0.05     # distance of three spelling words to the second best three
PARTS = {single(word): meaning for word, meaning in (ALPHABET | DIGITS).items()}


def parts_of(word: str) -> list[list[str]]:
    """All ways to read a word as spelling words and digits that were written together."""
    if not word:
        return [[]]
    return [[meaning, *rest] for part, meaning in PARTS.items() if word.startswith(part) for rest in parts_of(word[len(part):])]


def separated(word: str) -> list[str]:
    """ "alphabravo" becomes two words, as long as there is only one way to read it."""
    joined = word not in ALPHABET and word not in DIGITS and len(word) <= LONGEST
    found = {tuple(parts) for parts in parts_of(single(word))} if joined else set()
    return list(next(iter(found))) if len(found) == 1 else [word]


def sound(word: str) -> str:
    """A word about as it is heard in German: "Ekko" and "Echo", "Alfer" and "Alpha" become the same."""
    for written, heard in (("ph", "f"), ("v", "f"), ("w", "f"), ("th", "t"), ("ch", "k"), ("ck", "k"), ("c", "k"), ("y", "i")):
        word = word.replace(written, heard)
    return re.sub(r"er\Z", "a", single(word))


def similar(word: str) -> str | None:
    """The one spelling word that was probably misheard, or None."""
    alike: dict[str, float] = {}
    for known, meaning in ALPHABET.items():
        alike[meaning] = max(alike.get(meaning, 0), SequenceMatcher(None, sound(word), sound(known)).ratio())
    (best, first), (_, second), *_ = sorted(alike.items(), key=lambda pair: -pair[1])
    return best if first >= ALIKE and first - second >= AHEAD else None


def likeness(word: str) -> dict[str, float]:
    """How much a word sounds like each of the spelling words; only those of about the same length."""
    alike: dict[str, float] = {}
    heard = sound(word)
    for known, meaning in ALPHABET.items():
        if abs(len(heard) - len(sound(known))) <= 2:
            alike[meaning] = max(alike.get(meaning, 0), SequenceMatcher(None, heard, sound(known)).ratio())
    return alike


def run_together(heard: list[str]) -> list[str] | None:
    """Three spelling words that were written as one or torn apart at wrong places, also misheard: "alfabrawofoxtrotz".

    None if not all of them are alike enough, or if something else would be nearly as good. A word that was
    heard right is never torn apart.
    """
    letters, whole = "".join(heard), []
    for number, word in enumerate(heard):
        if word in ALPHABET:
            begin = len("".join(heard[:number]))
            whole.append((begin, begin + len(word)))
    lengths = range(4, 11)
    if not 3 * lengths[0] <= len(letters) <= LONGEST_CODE:
        return None
    parts = {(i, i + size): max(alike.items(), key=lambda pair: pair[1], default=("", 0.0))
             for i in range(len(letters)) for size in lengths if i + size <= len(letters) and (alike := likeness(letters[i:i + size])) is not None}
    found: dict[tuple[str, ...], float] = {}
    for i in lengths:
        for j in range(i + lengths[0], len(letters) - lengths[0] + 1):
            cuts = (0, i), (i, j), (j, len(letters))
            pieces = [parts.get(part, ("", 0.0)) for part in cuts]
            if all(word in cuts for word in whole) and min(ratio for _, ratio in pieces) >= ALIKE:
                meant = tuple(meaning for meaning, _ in pieces)
                found[meant] = max(found.get(meant, 0), sum(ratio for _, ratio in pieces) / 3)
    ranked = sorted(found.items(), key=lambda pair: -pair[1])
    clear = ranked and (len(ranked) == 1 or ranked[0][1] - ranked[1][1] >= CLEARLY)
    return list(ranked[0][0]) if clear else None


def put_right(tokens: list[str]) -> list[str]:
    """Spelling words before three digits at the end, also misheard ones. The code must still be right as a whole."""
    if len(tokens) < 5 or not all(token.isdigit() for token in tokens[-3:]):
        return tokens
    begin, end = tokens[:-3], tokens[-3:]
    if not all(token in ALPHABET for token in begin[-3:]):
        # The words of the name come first.
        start = next((i for i, token in enumerate(begin) if token not in INTRODUCTION), len(begin))
        for first in range(start + 1, len(begin)):
            if spelled := run_together(begin[first:]):
                return [*begin[:first], *spelled, *end]
    if len(tokens) < 6:
        return tokens
    for i in range(len(begin) - 2, 0, -1):
        if (joined := begin[i] + begin[i + 1]) in ALPHABET:
            begin[i:i + 2] = [joined]                            # "Fox Trott"
    return [*begin[:-3], *(token if token in ALPHABET else similar(token) or token for token in begin[-3:]), *end]


def command_before(text: str) -> tuple[str, str]:
    """A command and the code that follows it in the same sentence: "Licht im Büro an, Autorisierung, Anna ...".

    The command is shown in the voice log, so it must not contain a part of the code.
    """
    found = ANNOUNCED.search(text)
    before, rest = (text[:found.start()].strip(" ,.;:-"), text[found.start():]) if found else ("", text)
    spelled = sum(token in ALPHABET for word in re.findall(r"\w+", before.casefold()) for token in separated(word))
    return (before, rest) if len(words(before).split()) > 1 and spelled < 2 and spoken_code(rest) else ("", text)


def spoken_code(text: str, *, expected: bool = False, exactly: bool = False) -> tuple[str, str] | None:
    """Name and code of a sentence. An empty code stands for something that only resembles one.

    Misheard spelling words are put right, except for a code that was typed: "exactly".
    """
    text = re.sub(r"\bx[ -]ray\b", "xray", text.casefold())
    apart, joined = ([token for word in re.findall(r"\w+", text) for token in
                      (list(word) if word.isdigit() else [DIGITS[word]] if word in DIGITS else read(word))]
                     for read in (separated, lambda word: [word]))
    for read in (apart, joined):
        while len(read) > 3 and read[-1] in AFTERWARDS and read[-2].isdigit():
            read.pop()
    # "Golfhotel um 8" must not become a code, so words are only taken apart if there are enough of them.
    letters = sum(token in ALPHABET for token in apart)
    enough = letters >= 3 or letters == 2 and all(token.isdigit() for token in apart[-3:])
    tokens = apart if enough else joined
    announced = ANNOUNCED.search(text)
    found = resembled(put_right(tokens) if expected or announced else tokens)
    if exactly:
        return found
    if found is None and not announced and len(tokens) <= LONGEST_SENTENCE and (right := put_right(tokens)) != tokens:
        # Nobody has announced it, but a name, three misheard spelling words and three digits are nothing else.
        return resembled(right)
    if found is None and announced and len(tokens) >= FEWEST and tokens[0] in INTRODUCTION - {"code", "computer", "akudiko", "bitte"} and "?" not in text:
        return "", ""           # also a code that was not understood at all must not reach the language model
    return found


def resembled(tokens: list[str]) -> tuple[str, str] | None:
    """Name and code of the words of a sentence, or None if they have nothing to do with one."""
    spelled = [i for i, token in enumerate(tokens) if token in ALPHABET]
    digits = [i for i, token in enumerate(tokens) if token.isdigit()]
    announced = any(token in INTRODUCTION - {"computer", "akudiko", "bitte"} for token in tokens)
    # "Golf mit Papa um 15 Uhr" is none: in a code the digits come last.
    pair = len(spelled) == 2 and spelled[1] - spelled[0] <= 2 and tokens[-1].isdigit()
    if not (len(spelled) >= 3 or pair or announced and (spelled or digits)):
        return None
    tail = tokens[-6:]
    name = " ".join(token for token in tokens[:-6] if token not in INTRODUCTION)
    if name and all(token in ALPHABET for token in tail[:3]) and all(token.isdigit() for token in tail[3:]):
        return name, code_of(tail)
    return name, ""


def code_of(tokens) -> str:
    return " ".join(ALPHABET.get(token, token) for token in tokens)


def typed_code(text: str) -> str | None:
    """Code entered in the options, without a name."""
    found = spoken_code(f"name {text}", exactly=True)
    return found[1] if found and found[0] == "name" and found[1] else None


def digest(code: str, salt: str) -> str:
    # Deliberately slow, because there are only some million codes.
    return hashlib.scrypt(code.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1).hex()


def protect(code: str) -> dict:
    salt = secrets.token_hex(16)
    return {"salt": salt, "hash": digest(code, salt)}


class VoiceCodes:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.clock = time.monotonic
        self.grants: dict[str, tuple[str, float]] = {}        # device -> person and end of the authorization
        self.questions: dict[str, tuple[str, float]] = {}     # device -> question that waits for the code
        self.requested: set[str] = set()                      # devices whose current answer needs a code
        self.expected: dict[str, float] = {}                  # device -> until when the next sentence is a code
        self.attempts = defaultdict(list)                     # device or person -> times of wrong codes
        # Commands for the private quarters of somebody else, and for locks
        self.orders: dict[str, float] = {}                    # device -> until when its code is good for one command
        self.fresh: set[str] = set()                          # devices whose code was said for the present sentence
        self.borrowed: set[tuple[str, str]] = set()           # device and entity that only this one command may switch
        self.spent: set[str] = set()                          # devices that have carried out this command

    def clear(self) -> None:
        self.grants.clear()
        self.questions.clear()
        self.expected.clear()
        self.requested.clear()
        for entries in (self.orders, self.fresh, self.borrowed, self.spent):
            entries.clear()

    @property
    def persons(self) -> dict[str, dict]:
        return self.c.options.get(PERSONS_OPTION, {})

    def person_at(self, pod: str) -> str | None:
        """Person whose beacon is closest to a device."""
        label = self.m.crew.closest(pod)
        return self.m.presence.person(label) if label else None

    def granted(self, pod: str) -> str | None:
        """Person who is authorized at a device and still there."""
        person, until = self.grants.get(pod, (None, 0.0))
        if person is None:
            return None
        if self.clock() >= until or self.m.crew.closest(pod) is None:
            del self.grants[pod]
            return None
        return person if self.person_at(pod) == person else None

    def update(self) -> None:
        """An authorization ends for good as soon as the beacon is gone, even if nobody asks meanwhile."""
        for pod in list(self.grants):
            self.granted(pod)

    def gate(self, pod: str) -> str | None:
        """None if somebody is authorized, otherwise what is missing."""
        if self.granted(pod):
            return None
        person = self.person_at(pod)
        if person is None:
            return NO_PERSON if self.m.crew.closest(pod) else NO_BEACON
        return REQUIRED if self.persons.get(person, {}).get("hash") else NO_CODE

    # Switching in private quarters

    def leads(self, pod: str) -> bool:
        """Whether the captain or Number One is at the device."""
        return self.m.crew.present(pod, (CAPTAIN, FIRST_OFFICER))

    def own_rooms(self, pod: str, comfort: bool = False) -> frozenset[str]:
        """Own private quarters in which a command is possible now: everything for the captain and Number One,
        for others only what is for their comfort, which is light and heating."""
        person = self.granted(pod)
        return frozenset(self.own(person, "areas")) if person and (comfort or self.leads(pod)) else frozenset()

    def other_rooms(self, pod: str) -> frozenset[str]:
        """Private quarters of all others, for one command of the captain or Number One."""
        if self.clock() >= self.orders.get(pod, 0.0) or not (person := self.granted(pod)) or not self.leads(pod):
            return frozenset()
        return frozenset(self.c.options.get("private_areas", [])) - set(self.own(person, "areas"))

    def obtainable(self, pod: str, comfort: bool = False) -> frozenset[str]:
        """Private quarters that the person at the device could open for a command by saying the code."""
        person = self.person_at(pod)
        if not self.has_code(pod):
            return frozenset()
        if self.leads(pod):
            return frozenset(self.c.options.get("private_areas", []))
        return frozenset(self.own(person, "areas")) if comfort else frozenset()

    def has_code(self, pod: str) -> bool:
        return bool(self.persons.get(self.person_at(pod), {}).get("hash"))

    def carried_out(self, pod: str, entity_ids: list[str]) -> None:
        if any((pod, entity_id) in self.borrowed for entity_id in entity_ids):
            self.spent.add(pod)

    def used_in(self, pod: str, areas: set[str | None]) -> None:
        if areas & self.other_rooms(pod):
            self.spent.add(pod)

    def use_for_lock(self, pod: str) -> bool:
        """Whether the code was said for this very sentence. It is used up by that."""
        known = pod in self.fresh and self.granted(pod) is not None and self.leads(pod)
        self.fresh.discard(pod)
        self.orders.pop(pod, None)
        return known

    def finish(self, pod: str | None) -> None:
        """The sentence is answered. A command that was carried out needs a new code the next time."""
        self.fresh.discard(pod)
        if pod in self.spent:
            self.spent.discard(pod)
            self.orders.pop(pod, None)
        self.borrowed = {entry for entry in self.borrowed if entry[0] != pod}

    def own(self, person: str | None, key: str) -> list[str]:
        """Private quarters ("areas") or calendars of a person."""
        return self.persons.get(person, {}).get(key, []) if person else []

    def locked_room(self, pod: str) -> str | None:
        """Answer to a request that is only about private quarters elsewhere, or None."""
        found = self.m.scope.understood(pod)
        options = self.c.options
        if not found or not found[0] <= set(options.get("private_areas", [])) - {self.c.verify_origin(pod)}:
            return None
        if found[0] <= self.m.authorized_areas(pod) | self.m.own_areas(pod):
            return None
        if found[0] <= set(self.own(self.person_at(pod), "areas")):
            return self.gate(pod)
        # Only for a command: the values of somebody else stay private.
        if self.m.scope.whole_house(pod) or not found[0] <= self.obtainable(pod):
            return FOREIGN
        return None if found[0] <= self.own_rooms(pod) | self.other_rooms(pod) else REQUIRED

    def begin(self, pod: str) -> None:
        self.requested.discard(pod)

    def keep(self, pod: str, question: str) -> None:
        """Remember what shall be answered after the code. Whatever is said next counts as the code."""
        self.questions[pod] = question, self.clock() + QUESTION_KEPT
        self.expected[pod] = self.clock() + QUESTION_KEPT

    def heard(self, pod: str | None, text: str) -> tuple[str, str] | None:
        """Name and code of a sentence. After "Autorisierung erforderlich" that is every sentence, also a
        misheard one, because a part of the code may be in it. Only "Abbrechen" and the like end the waiting,
        and the same question again is answered as before."""
        until = self.expected.pop(pod, 0.0)
        awaited = self.clock() < until
        if awaited and only_called(text):
            self.expected[pod] = until             # the code follows now
            return None
        command, rest = command_before(text)
        if code := spoken_code(rest, expected=awaited):
            if command and (not awaited or all(code)):
                self.questions[pod] = command, self.clock() + QUESTION_KEPT
            return code
        if awaited and self.repeated(pod, text):
            return None                            # asks for the code once more
        if awaited and ends(text):
            self.questions.pop(pod, None)
            return None
        return ("", "") if awaited else None

    def repeated(self, pod: str | None, text: str) -> bool:
        """Whether somebody only asks the same again. Word for word, because everything else may be a part of the code."""
        question, until = self.questions.get(pod, ("", 0.0))
        return bool(words(question)) and self.clock() < until and words(question) in (
            words(text), words(only_question(well_heard(text))))

    async def redeem(self, pod: str, spoken: tuple[str, str]) -> tuple[str, str | None]:
        """Answer to a spoken code, and the question that can be answered now."""
        name, code = spoken
        person, now = self.person_at(pod), self.clock()
        waiting = [self.attempts[key] for key in {pod, person} - {None}]
        for times in waiting:
            if times and now - times[-1] >= LOCKED:
                times.clear()
        state = self.c.hass.states.get(person) if person else None
        full = state.name.casefold().split() if state else []
        names = {" ".join(re.findall(r"\w+", " ".join(words))) for words in (full, full[:1]) if words}
        config = self.persons.get(person, {})
        # The calculation always runs, so that the duration tells nothing.
        known = config if config.get("hash") else {"salt": "00" * 16, "hash": ""}
        result = await self.c.hass.async_add_executor_job(digest, code or "-", known["salt"])
        right = hmac.compare_digest(result, known["hash"]) and bool(code) and name in names
        locked = any(len(times) >= ATTEMPTS for times in waiting)
        if locked or not right:
            reason = (OFTEN if locked else NOBODY if person is None else NOT_SET if not config.get("hash")
                      else INCOMPLETE if not code else OTHER_NAME if name not in names else WRONG)
            voice_log.write(self.c, pod, f"Autorisierungscode abgelehnt: {reason}")
            for times in [] if locked else waiting:
                times.append(now)
            if now < self.questions.get(pod, (None, 0.0))[1]:
                self.expected[pod] = now + AGAIN
            return DENIED, None
        for times in waiting:
            times.clear()
        self.grants[pod] = person, now + VALID
        self.orders[pod] = now + VALID
        self.fresh.add(pod)
        question, until = self.questions.pop(pod, (None, 0.0))
        return ACCEPTED, question if now < until else None
