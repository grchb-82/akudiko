"""Sentences that ask for the briefing of the day."""
import re

NAME = (r"(?:tages[ -]?brief\w*|(?:daily|dailey|deli|täglich\w*)[ -]?brief\w*|(?:morgen[ -]?)?briefing|tages(?:überblick|übersicht|zusammenfassung)"
        r"|lagebericht)")
ASKED = re.compile(
    rf"(?:(?:gib|gebe|starte?|lies|lese|sage?|mache?|zeige?) (?:mir |uns )?)?(?:(?:das|ein|mein|unser|den|die|meinen|meine) )?{NAME}"
    r"(?: (?:vor|an|starten|vorlesen))?"
    r"|was steht (?:bei (?:mir|uns) )?(?:heute )(?:bei (?:mir|uns) )?(?:alles |so )*an"
    r"|was ist heute (?:alles |so )*(?:wichtig|los)"
    r"|(?:gib|gebe) (?:mir |uns )?(?:einen |den )?(?:kurzen )?überblick(?: (?:über (?:den|meinen|unseren) tag|für heute))?"
    r"|wie sieht (?:mein|der|unser) (?:heutiger )?tag (?:heute )?aus")


def asks_for_briefing(sentence: str) -> bool:
    """"sentence" is in lower case and without punctuation, see sentences.words."""
    return ASKED.fullmatch(sentence) is not None
