"""What children ask about their vocabulary: "Wie viele Vokabeln in Englisch 4 offen?", "Bin ich mit Französisch fertig?"."""
from __future__ import annotations

from dataclasses import dataclass
import re

from ..sentences import LONGEST, is_question, words

OPEN, DONE, LENGTH, LEARNED, LAST, PACE, NEXT, PAST, UNABLE, STUDY = (
    "open", "done", "length", "learned", "last", "pace", "next", "past", "unable", "study")
CARDS = re.compile(r"\b(?P<subject>\w{3,}?)?vokabeln?\b")
JOINED = re.compile(r"\bpro ?vokabeln?\b")
# Subject as spoken -> how titles of books write it
LANGUAGES = {"englisch": ("englisch", "english"), "französisch": ("französisch", "français", "francais", "french"), "latein": ("latein", "latin"),
             "spanisch": ("spanisch", "español", "espanol", "spanish"), "italienisch": ("italienisch", "italiano", "italian"),
             "russisch": ("russisch", "russian"), "griechisch": ("griechisch", "greek"), "deutsch": ("deutsch", "german")}
SHORT_NAMES = {"franz": "französisch", "franze": "französisch", "english": "englisch", "latain": "latein"}
NUMBERS = {name: str(number) for number, name in enumerate(("null", "eins", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun", "zehn"))}
TOPICS = (
    (UNABLE, re.compile(r"\b(?:starte?|beginne?|öffne|frage? .*\bab|frag mich|abfrag\w*|abfrage|abhören|übe? mit|teste?)\b")),
    (PACE, re.compile(r"\b(?:sekunden|wie (?:lange?|schnell|viel zeit)\b.*\b(?:pro|je|für eine|für jede)|im schnitt|durchschnitt\w*)\b")),
    (LAST, re.compile(r"\bwann\b.*\b(?:zuletzt|letzte\w*|gelernt|geübt)\b")),
    (NEXT, re.compile(r"\b(?:morgen|übermorgen|nächste\w*)\b")),
    (PAST, re.compile(r"\b(?:gestern|vorgestern|letzte\w*|diese woche|insgesamt gelernt|montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag)\b")),
    (LENGTH, re.compile(r"\bwie (?:lange?|viel zeit|viele minuten)\b")),
    (DONE, re.compile(r"\b(?:fertig|abgeschlossen|durch|erledigt|geschafft)\b|^(?:habe?|hat|haben) .*\balle\b.*\b(?:gelernt|geübt|gemacht)\b")),
    (LEARNED, re.compile(r"\b(?:gelernt|geübt|wiederholt|geschafft|gemacht)\b")),
)
# Everything that is no question about the cards themselves.
OTHER_MATTER = re.compile(r"\b(?:heisst|heissen|bedeutet|übersetz\w*|schreibt man|buchstabier\w*|erinner\w*|trage?|lösche?|setze?|schreibe? (?:auf|in)|"
                          r"bescheid|termin|kalender|liste|einkauf\w*|timer|wecker|test|arbeit|prüfung|schreibe ich|schreiben wir|hausaufgaben?|lehrer\w*|unterricht|stunde|"
                          r"fällt|stundenplan|raum|deck|licht|musik|radio|auto|wetter)\b")
# Without the word "Vokabeln" a subject alone is not enough.
ABOUT_LEARNING = re.compile(r"\b(?:fertig|noch lernen|noch üben|wie (?:viel|lange?)\b.*\b(?:noch|brauche|muss|lernen)|gelernt|geübt|durch|geschafft|dran)\b")
LEARN_LONG = re.compile(r"wie (?:lange?|viel zeit) (?:muss|soll|brauche?|braucht) (?P<who>\w+)(?: (?:heute|denn|noch|für die|mit den))*(?: (?:lernen|üben))?")
NONE_LEFT = re.compile(r"(?:hat|habe?|haben|sind|gibt)\b.*\bkeine?\b")      # "Hat Anna keine offenen Vokabeln?"
YES_NO = re.compile(r"(?:hat|habe?|haben|ist|sind|bin|muss|müssen|gibt)\b")
NAMED = re.compile(r"\b(?:bei|für|von|hat|muss|soll|braucht|ist|haben|müssen|brauchen) (\w+)")
FOLLOWS = re.compile(r"(?:und|oder)(?: (?:was ist|wie ist es|wie sieht es))?(?: (?:mit|bei|in|für|von|im))?(?: (?:der|die|dem|das))?(?: aus)? (?P<what>.+)")
FILL = frozenset("durchschnittszeit durchschnittswert durchschnittliche tempo lernzeit wie viele viel wieviel welche welches was sind ist sein noch offen fällig heute denn eigentlich in im für mit bei von der die das den dem des "
                 "ein eine einen ich mir mich mein meine meinen meiner du wir uns er sie es hat habe hab haben hast muss müssen soll sollen lernen gelernt "
                 "üben geübt wiederholen wiederholt fertig schon alle alles gibt bin gerade jetzt zu zum lange lang brauche braucht brauchen sekunden pro je "
                 "jede schnitt durchschnitt durchschnittlich am zuletzt letzte letzten letztes mal wann buch fach band schnell zeit minuten stück karten "
                 "und oder auch nur bitte zeige zeig sag sage nenne nenn mal da dran drin übrig geschafft gemacht abgeschlossen durch erledigt morgen "
                 "übermorgen gestern dort kann kannst stehen steht an auf laut phase phase6 sechs mathemarch starte start abfrage frage ab los "
                 "keine keinen keiner offene offenen offener machen hier tun erledigen schaffen denn nun aktuell insgesamt ungefähr etwa genau überhaupt wieder so man einer vom beim wurden wurde worden".split())


@dataclass(frozen=True)
class Asked:
    topic: str
    subject: str = ""                # "englisch", or another word of a title
    number: str = ""                 # "4" of "Englisch 4" or "Access 4"
    titled: str = ""                 # "access" of "Access 4": certainly a part of a title, also if no book has it
    words: tuple[str, ...] = ()      # what is left: perhaps the name of a child or a part of a title
    person: str = ""                 # word where the name of a child belongs, for example after "bei"
    myself: bool = False
    today: bool = False
    yes_no: bool = False             # the answer has to begin with yes or no

    @property
    def label(self) -> str:
        """The book as it was called."""
        return f"{self.subject[:1].upper()}{self.subject[1:]} {self.number}".strip() if self.subject else ""


def subject_of(word: str) -> str | None:
    word = SHORT_NAMES.get(word, word)
    return word if word in LANGUAGES else None


def number_after(spoken: list[str], position: int) -> str:
    """ "4" of "Englisch 4", "Access Vier" or "Englisch Band 4"."""
    following = spoken[position + 1:position + 3]
    following = following[1:] if following[:1] in (["band"], ["buch"]) else following
    word = following[0] if following else ""
    return NUMBERS.get(word, word if word.isdigit() else "")


def details(sentence: str) -> dict:
    """Subject, number of the book and the remaining words."""
    joined = [match["subject"] for match in CARDS.finditer(JOINED.sub(" ", sentence)) if match["subject"]]
    spoken = [*CARDS.sub(" ", JOINED.sub(" ", sentence)).replace("-", " ").split(), *joined]
    subject, number, titled, rest = "", "", "", []
    for position, word in enumerate(spoken):
        if found := subject_of(word) or subject_of(word.removesuffix("s")):
            subject = found
            number = number_after(spoken, position)
        elif word not in FILL and not word.isdigit() and word not in NUMBERS:
            rest.append(word)
            if not number and len(word) > 3 and (number := number_after(spoken, position)):
                titled = word
    return {"subject": subject, "number": number, "titled": titled, "words": tuple(rest), "today": "heute" in spoken,
            "person": next((name for name in NAMED.findall(sentence) if name in rest), ""),
            "myself": bool(re.search(r"\b(?:ich|mir|mich|meine?[nr]?)\b", sentence))}


def vocabulary_question(text: str) -> Asked | None:
    """What a sentence asks about the vocabulary, or None if it is about something else."""
    if len(text) > LONGEST:
        return None
    sentence = words(text)
    cards = CARDS.search(sentence)
    found = details(sentence)
    if OTHER_MATTER.search(CARDS.sub(" ", sentence)):
        return None
    if not cards and not (is_question(text) and ((found["subject"] and ABOUT_LEARNING.search(sentence)) or LEARN_LONG.fullmatch(sentence))):
        return None
    if not cards and not found["subject"]:
        return Asked(STUDY, **found)
    topic = next((topic for topic, pattern in TOPICS if pattern.search(sentence)), DONE if NONE_LEFT.match(sentence) else OPEN)
    return Asked(topic, **found, yes_no=topic == DONE or topic == OPEN and YES_NO.match(sentence) is not None)


def follow_up(text: str, before: Asked) -> Asked | None:
    """ "Und in Französisch?" asks the same for another book, "Und Anna?" for somebody else."""
    if len(text) > LONGEST or (match := FOLLOWS.fullmatch(words(text))) is None:
        return None
    found = details(match["what"])
    if not found["subject"] and not (found["words"] or found["myself"]) or len(found["words"]) > 2:
        return None
    if not found["subject"]:
        found |= {"subject": before.subject, "number": found["number"] or before.number}
    return Asked(before.topic, **{**found, "today": before.today}, yes_no=before.yes_no)
