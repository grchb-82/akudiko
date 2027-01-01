"""German number words become digits where they are a time, an amount or a date.

The speech recognition writes "achtzehn Uhr" or "18 Uhr", as it likes. The fixed sentences only know the
digits. Names such as "Phase sechs" and idioms such as "die drei" stay as they were said.
"""
from __future__ import annotations

import re

ONES = ("null", "ein", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun", "zehn", "elf", "zwölf", "dreizehn", "vierzehn",
        "fünfzehn", "sechzehn", "siebzehn", "achtzehn", "neunzehn")
TENS = {2: "zwanzig", 3: "dreißig", 4: "vierzig", 5: "fünfzig", 6: "sechzig", 7: "siebzig", 8: "achtzig", 9: "neunzig"}
MONTHS = ("januar", "februar", "märz", "april", "mai", "juni", "juli", "august", "september", "oktober", "november", "dezember")


def below_hundred(number: int) -> str:
    if number < 20:
        return ONES[number]
    tens, ones = divmod(number, 10)
    return f"{ONES[ones]}und{TENS[tens]}" if ones else TENS[tens]


def spellings(number: int) -> set[str]:
    """All ways to write a number below 1000."""
    hundreds, rest = divmod(number, 100)
    end = {"eins", "ein"} if rest == 1 else {below_hundred(rest)} if rest or not hundreds else {""}
    begin = {"hundert", "einhundert"} if hundreds == 1 else {f"{ONES[hundreds]}hundert"} if hundreds else {""}
    found = {first + link + last for first in begin for last in end for link in ({"", "und"} if first and last else {""})}
    return found | {word.replace("ß", "ss") for word in found}


WORDS = {word: number for number in range(1000) for word in spellings(number)} | {"zwo": 2}
ORDINALS = {1: "erst", 3: "dritt", 7: "siebt", 8: "acht"}
DAYS = {word + "en": number for number in range(1, 32)
        for word in {ORDINALS.get(number, below_hundred(number) + ("t" if number < 20 else "st"))}}
DAYS |= {word.replace("ß", "ss"): number for word, number in DAYS.items()}


# Any word; whether it is a number is looked up, which is much faster than a pattern with two thousand words.
WORD = r"[a-zäöüß]+"
UNIT = r"(?:prozent|%|grad|kelvin|sekunden|minuten|stunden|tagen?|wochen|uhr)"
CLOCK = re.compile(rf"\b(?P<hour>{WORD}|\d{{1,2}})(?P<word> uhr\b)(?: (?P<minute>{WORD})\b(?! ?{UNIT}\b))?", re.IGNORECASE)
THOUSANDS = re.compile(r"\b(?P<thousands>[a-zäöüß]*?)tausend(?:und)?(?P<rest>[a-zäöüß]*)(?= kelvin\b)", re.IGNORECASE)
DECIMAL = re.compile(rf"\b(?P<whole>{WORD}|\d{{1,3}}) komma (?P<part>{WORD}|\d)(?= {UNIT}(?!\w))", re.IGNORECASE)
AMOUNT = re.compile(rf"\b(?P<number>{WORD})(?= {UNIT}(?!\w))", re.IGNORECASE)
DATE = re.compile(rf"\b(?P<day>{WORD})(?= (?:{'|'.join(MONTHS)})\b)", re.IGNORECASE)
SINGLE = frozenset({"ein", "eins"})      # "ein Grad wärmer" and "eine Stunde" have sentences of their own


def value(word: str | None) -> str | None:
    """Digits of a number word; None if it is none."""
    if not word or word.isdigit():
        return word or None
    number = WORDS.get(word.casefold())
    return None if number is None else str(number)


def digits(text: str) -> str:
    def clock(match: re.Match) -> str:
        hour, minute = value(match["hour"]), value(match["minute"])
        if hour is None:
            return match[0]
        rest = match["minute"] or ""
        return f"{hour}{match['word']}{f' {minute or rest}' if rest else ''}"

    def kelvin(match: re.Match) -> str:
        thousands, rest = value(match["thousands"] or "ein"), value(match["rest"] or "null")
        return match[0] if thousands is None or rest is None else str(1000 * int(thousands) + int(rest))

    def decimal(match: re.Match) -> str:
        whole, part = value(match["whole"]), value(match["part"])
        return match[0] if whole is None or part is None else f"{whole},{part}"

    def amount(match: re.Match) -> str:
        word = match["number"]
        return word if word.casefold() in SINGLE else value(word) or word

    def day(match: re.Match) -> str:
        number = DAYS.get(match["day"].casefold())
        return match[0] if number is None else f"{number}."
    return DATE.sub(day, AMOUNT.sub(amount, DECIMAL.sub(decimal, THOUSANDS.sub(kelvin, CLOCK.sub(clock, text)))))
