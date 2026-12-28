"""What the language model is asked during the battle, and how its answers are read. Pure logic.

The model is the game master: it tells the story, invents peoples and ships, understands free orders and
proposes what the opponent does. Every answer is checked; battle_rules.py decides what it changes.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import json
from random import Random
import re

from .battle_blueprint import DESCRIPTION, packed
from .battle_peoples import BLUEPRINT, DICE, FREE_COLORS, People, valid_name
from .battle_rules import ATTACK, CRUISE, IDEAS, KINDS, NOTHING, OPEN_SPACE, PLACES, RETREAT, Battle, Mission, Turn

LONGEST = 240                          # letters of a story
PLANS = {"angriff": ATTACK, "lauern": CRUISE, "rückzug": RETREAT}
# Only the rules let an opponent give up, so a story must not say it.
OBEYING = re.compile(r"\b(?:gehorch\w*|befolg\w*|kapitulier\w*|(?:ergeben|ergibt) sich|(?:geben|gibt) auf|(?:senken|senkt) ihre schilde|"
                     r"fliehen|flieht|(?:ziehen|zieht) sich zurück|(?:stellen|stellt) das feuer ein|einverstanden|na gut|jawohl)\b", re.IGNORECASE)
TONE = ("Du leitest ein kurzes, kindgerechtes Weltraumspiel als Bordstimme eines Raumschiffs. Sprich Deutsch, spannend und mit etwas Humor. "
        "Niemand stirbt oder wird verletzt. Benutze keine Werkzeuge. Sage immer „Schilde“, nie „Schilder“. ")
STORY_TASK = TONE + (
    'Antworte nur mit JSON: {"erzaehlung": "...", "absicht": "..."}. erzaehlung sind ein oder zwei kurze gesprochene Sätze an den Captain '
    "über das, was gerade passiert ist. Halte dich genau an die Tatsachen: kein weiterer Treffer, kein Sieg, keine Niederlage, keine Zahlen, "
    "keine Frage. Nenne kein anderes Volk als den Gegner. absicht ist, was der Gegner als Nächstes vorhat, passend zu seinem Wesen: angriff, lauern oder rückzug.")
ORDER_TASK = TONE + (
    'Der Captain gibt einen freien Befehl. Antworte nur mit JSON: {"empfaenger": "...", "erzaehlung": "...", "wirkung": "...", "staerke": 1, '
    '"absage": "..."}. Befehle gelten nur für unsere Crew. Der Gegner gehorcht dem Captain nie. empfaenger ist gegner, wenn der Captain den '
    "Gegner anspricht oder ihm etwas befiehlt, sonst crew. erzaehlung sind ein oder zwei kurze gesprochene Sätze darüber, was unsere Crew tut, "
    "ohne Zahlen, ohne Frage, ohne Sieg oder Niederlage und ohne zu sagen, was der Gegner daraufhin tut. Nenne kein anderes Volk als den Gegner. "
    "absage ist nur bei einem Funkspruch nötig: ein kurzer Satz, mit dem der Gegner ihn ablehnt, passend zu seinem Wesen. wirkung ist genau eines dieser Wörter: waffen (mehr Energie für den nächsten Schuss), "
    "schilde (mehr Energie für die Schilde), reparatur, scan, ziel (gezielter Schuss auf eine Stelle), störung (Systeme des Gegners stören), "
    "funk (Funkspruch, Überreden, Verhandeln), finte (Täuschung oder Manöver), nichts. "
    "staerke ist 1 für eine schwache, 2 für eine gute und 3 für eine besonders kluge oder überzeugende Idee.")
MISSION_TASK = TONE + "Du bereitest die nächste Mission vor. Antworte nur mit JSON."
SHIP_TASK = "Du entwirfst Raumschiffe für ein kindgerechtes Spiel. Benutze keine Werkzeuge. " + DESCRIPTION
# What an effect means, for the language model
FACTS = {
    "a": "Der Gegner taucht auf.", "p": "Unsere Phaser haben getroffen.", "P": "Unsere Phaser haben nicht getroffen.",
    "t": "Unser Torpedo hat getroffen.", "T": "Unser Torpedo ging vorbei.", "s": "Unsere Schilde sind jetzt oben.",
    "S": "Unsere Schilde sind jetzt unten.", "v": "Wir sind ausgewichen.", "i": "Wir haben den Gegner gescannt.",
    "q": "Unsere Schilde arbeiten mit einer neuen Frequenz.", "b": "Die Crew hat den Befehl des Captains ausgeführt.",
    "e": "Der Gegner hat uns mit Strahlenwaffen getroffen.", "f": "Ein Torpedo des Gegners hat uns getroffen.",
    "g": "Der Gegner hat unsere Schilde getroffen.", "k": "Ein Torpedo des Gegners hat unsere Schilde getroffen.",
    "z": "Unsere Schilde sind ausgefallen.", "x": "Der Gegner hat uns verfehlt.", "c": "Der Gegner hat sich getarnt.",
    "j": "Der Gegner stört unsere Zielerfassung.", "h": "Unsere Technik hat Hilfsenergie gefunden.",
    "d": "Beim Gegner ist etwas durchgebrannt.", "y": "Die Schilde des Gegners sind zusammengebrochen.",
    "u": "Der Gegner hat sich an unsere Waffe angepasst.", "m": "Das Schiff des Gegners repariert sich selbst.",
    "o": "Beide Schiffe sind entkommen.", "w": "Der Gegner ist besiegt.", "l": "Wir müssen uns zurückziehen, der Einsatz ist verloren."}


@dataclass(frozen=True)
class Tale:
    """Answer to a turn or to a free order."""
    story: str = ""
    plan: int | None = None
    idea: str = NOTHING
    strength: int = 1
    unclear: bool = True               # the model did not say what a free order means
    to_them: bool = False              # the captain has spoken to the opponent
    refusal: str = ""                  # answer of the opponent to a radio message


def cleaned(story) -> str:
    """Whole spoken sentences of the language model without questions; empty if nothing useful is left."""
    if not isinstance(story, str) or "AKUDIKO_" in story:
        return ""
    text = " ".join(re.sub(r"[*_#`>|\[\]{}]+", " ", story).split())
    text = re.sub(r"(?i)\b(schutz)?(s)childer(n?)\b", lambda word: f"{word[1] or ''}{word[2]}childe{word[3]}", text)
    kept = ""
    for sentence in re.findall(r"[^.!?]+[.!?]+[“”\"»]*", text):
        if not sentence.strip(" “”\"»").endswith("?") and len(kept) + len(sentence) <= LONGEST:
            kept += sentence
    return kept.strip()


def fields(answer: str | None) -> dict | None:
    """JSON object of an answer, also with some text around it."""
    text = answer or ""
    try:
        data = json.loads(text[text.index("{"):text.rindex("}") + 1])
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def honest(story: str) -> str:
    """The story without sentences in which the opponent does what only the rules may decide."""
    return " ".join(sentence.strip() for sentence in re.findall(r"[^.!?]+[.!?]+[“”\"»]*", story) if not OBEYING.search(sentence))


def read_tale(answer: str | None) -> Tale:
    data = fields(answer)
    if data is None:
        # A model that only tells the story is also welcome, half of a JSON object is not.
        return Tale() if "{" in (answer or "") else Tale(cleaned(answer))
    idea = str(data.get("wirkung", "")).strip().casefold().replace("stoerung", "störung")
    strength = data.get("staerke")
    return Tale(cleaned(data.get("erzaehlung")), PLANS.get(str(data.get("absicht", "")).strip().casefold().replace("rueckzug", "rückzug")),
                idea if idea in IDEAS else NOTHING, strength if type(strength) is int and 1 <= strength <= 3 else 1,
                idea not in IDEAS, str(data.get("empfaenger", "")).strip().casefold() == "gegner", honest(cleaned(data.get("absage"))))


def situation(battle: Battle) -> str:
    people = battle.people
    place = "" if battle.place == OPEN_SPACE else f" Ort: {PLACES[battle.place]}."
    damaged = " Das Schiff des Gegners ist beschädigt." if battle.damaged or battle.foe < 40 else ""
    hidden = " Der Gegner ist getarnt." if battle.hidden else ""
    return (f"Weltraumspiel, Mission {battle.mission}. Einziger Gegner: {battle.kind.name} „{battle.name}“ der {people.name} "
            f"({people.traits}; {battle.kind.note}).{f' {people.past}' if people.past else ''}{place}{damaged}{hidden}")


def story_question(battle: Battle, turn: Turn) -> str:
    facts = " ".join(FACTS[effect.code] for effect in turn.effects)
    ending = f" Ende: {battle.ending}" if battle.won else ""
    return f"{situation(battle)} Gerade passiert: {facts}{ending}"


def order_question(battle: Battle, order: str) -> str:
    return f"{situation(battle)} Schwachstelle des Gegners: {battle.people.weakness}. Befehl des Captains: „{order.replace('„', '').replace('“', '')}“"


def mission_question(people: People | None) -> str:
    """The next mission against a people that is known, or against one that has to be invented."""
    common = ('"schiff": Name des gegnerischen Schiffs (höchstens 12 Buchstaben), "ort": eines von ' + ", ".join(PLACES) + ', "anlass": zwei kurze '
              "gesprochene Sätze an den Captain, warum es zur Begegnung kommt und was der Gegner funkt (keine Frage, keine Zahlen, kein anderes Volk)")
    if people:
        known = f" {people.past}" if people.past else ""
        return f"Einziger Gegner sind die {people.name}: {people.traits}.{known} Felder: {common}."
    return ('Erfinde ein neues Volk, das es in keinem Film und keiner Serie gibt. Felder: "volk": Name in der Mehrzahl (höchstens 12 Buchstaben), '
            f'"wesen": höchstens zehn Wörter, "klasse": eines von {", ".join(kind.name for kind in KINDS)}, "schwachstelle": ein Wort, '
            f'"list": 0 bis 10 (wie gern es täuscht), {common}.')


def ship_question(mission: Mission) -> str:
    return (f"Entwirf das Schiff der {mission.people.name}: {mission.people.traits}. Klasse: {KINDS[mission.people.ships[0][1]].name}. "
            f"Schwachstelle: {mission.people.weakness}.")


def read_mission(answer: str | None, people: People | None, random: Random) -> Mission | None:
    data = fields(answer)
    if data is None:
        return None
    if people is None and (people := new_people(data, random)) is None:
        return None
    place = str(data.get("ort", "")).strip().casefold()
    return Mission(people, valid_name(data.get("schiff")), cleaned(data.get("anlass")),
                   next((number for number, name in enumerate(PLACES) if name.casefold() == place), None))


def new_people(data: dict, random: Random) -> People | None:
    name, traits = valid_name(data.get("volk")), short(data.get("wesen"), 90)
    if not name or not traits:
        return None
    kind = next((number for number, kind in enumerate(KINDS) if kind.name.casefold() == str(data.get("klasse", "")).strip().casefold()),
                random.randrange(len(KINDS)))
    cunning = data.get("list")
    return People(name, traits, ((DICE, kind),), random.choice(FREE_COLORS),
                  cunning=max(0, min(.5, cunning / 20)) if type(cunning) in (int, float) else .15,
                  changes=round(random.uniform(.1, .5), 2), weakness=short(data.get("schwachstelle"), 24) or "Antrieb", invented=True)


def with_ship(people: People, answer: str | None) -> People:
    """The same people with the ship that the model has drawn, if there is one."""
    blueprint = packed(answer)
    return replace(people, blueprint=blueprint, ships=((BLUEPRINT, people.ships[0][1]),)) if blueprint else people


def short(text, longest: int) -> str:
    """One harmless line."""
    line = " ".join(re.sub(r"[^\w äöüÄÖÜß,.'-]+", " ", text).split()) if isinstance(text, str) else ""
    return line if len(line) <= longest else line[:longest].rsplit(" ", 1)[0].rstrip(" ,.-")
