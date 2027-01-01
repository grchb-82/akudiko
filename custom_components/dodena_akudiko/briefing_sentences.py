"""Sentences that ask for the briefing of the day."""
import re

# "Tag is briefing" is a misheard "Tagesbriefing".
NAME = (r"(?:tag(?:es| es| is| ist)?[ -]?brief\w*|(?:daily|dailey|deli|täglich\w*)[ -]?brief\w*|(?:morgen[ -]?)?briefing|tages(?:überblick|übersicht|zusammenfassung)"
        r"|tages?[ -]?(?:bericht|prüf(?:ing|ung)|brief hin)|lagebericht)")
TODAY = r"(?: (?:für |von )?heute)?"
# "Briefing für Lukas"; a day is no person
NO_PERSON = (r"(?:heute|morgen|übermorgen|gestern|montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|de[nmr]|die|das|diese\w*|"
             r"nächste\w*)\b")
PERSON = rf"(?: (?:für|von) (?!{NO_PERSON})(?P<person>\S+(?: (?!{NO_PERSON}|vor\b|an\b|starten|vorlesen)\S+)?))?"
ASKED = re.compile(
    rf"(?:(?:gib|gebe|starte?|lies|lese|sage?|mache?|zeige?) (?:mir |uns )?)?(?:(?:das|ein|mein|unser|den|die|meinen|meine) )?{NAME}"
    rf"{TODAY}{PERSON}{TODAY}(?: (?:vor|an|starten|vorlesen))?"
    r"|was steht (?:bei (?:mir|uns) )?(?:heute )(?:bei (?:mir|uns) )?(?:alles |so )*an"
    r"|was ist heute (?:alles |so )*(?:wichtig|los)"
    r"|(?:gib|gebe) (?:mir |uns )?(?:einen |den )?(?:kurzen )?überblick(?: (?:über (?:den|meinen|unseren) tag|für heute))?"
    r"|wie sieht (?:mein|der|unser) (?:heutiger )?tag (?:heute )?aus")


# The beginning is often misheard: "Googlementales Briefing", "Gut mir mein Tagesbrief hin", "Ich gebe mir meinen Tagesbericht"
ENDS = re.compile(r"(?:\w*briefing|tages?[ -]?brief(?: ?hin)?|tages?[ -]?(?:bericht|prüf(?:ing|ung)))$")
SHORT, LONGEST = 6, 80      # words, letters
OTHER_MATTER = re.compile(r"(?:wann|wo|wer|warum|wieso|wie|was (?:ist|heisst|bedeutet)|hast|habe?|hatte|ist|war|erinner|trag|setz|lösch|streich|"
                          r"verschieb|schreib|sag \w+ dass|stopp|beende|kein)|.*\b(?:habe?|haben|hat|morgen|um|kein|keine|keinen|nicht|aus|nach|vor dem|beim|zum)\b")


def asks_for_briefing(sentence: str) -> bool:
    """"sentence" is in lower case and without punctuation, see sentences.words."""
    return (ASKED.fullmatch(sentence) is not None or len(sentence) <= LONGEST and len(sentence.split()) <= SHORT and ENDS.search(sentence) is not None
            and OTHER_MATTER.match(sentence) is None)


def person_of(sentence: str) -> str | None:
    """Person whose day somebody asks for; None if it is the one who is asking."""
    match = ASKED.fullmatch(sentence)
    name = match["person"] if match else None
    return None if name in ("mich", "mir", "uns", "alle") else name
