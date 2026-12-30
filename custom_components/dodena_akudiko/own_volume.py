"""How loud AKUDIKO itself speaks, changed by voice."""
from __future__ import annotations

import re

from .const import CONFIRMED
from .policy import Denied
from .refusal import Refusal
from .sentences import words

SPEAKER_NAME = "Lautsprecher"
STEP = 0.1                        # 6 dB, see tone_level.h
QUIETEST, LOUDEST = 0.35, 1.0     # the same range as in the settings of the device
SELF = r"(?:es|das|(?:die |deine )?lautstärke(?: von (?:akudiko|dir))?|(?:die |deine )?(?:stimme|sprache|ansagen?)|dich)"
CHANGE = r"(?:(?:etwas|ein bisschen|ein wenig|viel|noch) )*(?P<change>lauter|leiser)"
SENTENCES = tuple(re.compile(pattern) for pattern in (
    rf"(?:mache?|stelle?|sprich|rede|sei)(?: {SELF})? {CHANGE}", rf"(?:{SELF} )?{CHANGE}(?: (?:sprechen|reden|stellen|machen))?",
    rf"(?:(?:mache?|stelle?|setze?) )?{SELF} auf (?P<percent>\d{{1,3}})(?: prozent)?(?: stellen)?",
    r"(?:(?:du bist|das ist|es ist|ist) )?(?:viel )?zu (?P<wrong>laut|leise)"))


def volume_command(text: str) -> tuple[int, int | None] | None:
    """Direction, or a level in percent."""
    sentence = words(text)
    for pattern in SENTENCES:
        if match := pattern.fullmatch(sentence):
            found = match.groupdict()
            if percent := found.get("percent"):
                return (0, int(percent)) if int(percent) <= 100 else None
            return 1 if "lauter" in (found.get("change"), "") or found.get("wrong") == "leise" else -1, None
    return None


class OwnVolume:
    def __init__(self, management):
        self.m = management
        self.c = management.c

    async def change(self, pod: str, direction: int, percent: int | None) -> str:
        """The confirmation, or a sentence if nothing can be changed."""
        if self.m.talk.answering(pod):
            # The microphone was open without a wake word: perhaps nobody meant the device.
            return Refusal("Meine Lautstärke ändere ich nur nach dem Aktivierungswort.", "ERST HEY AKUDIKO")
        from .coordinator import pod_entity
        self.c.verify_origin(pod)
        entity_id = pod_entity(self.c.hass, pod, "media_player", SPEAKER_NAME)
        state = self.c.hass.states.get(entity_id) if entity_id else None
        level = state.attributes.get("volume_level") if state else None
        if not isinstance(level, (int, float)):
            raise Denied("unavailable")
        wanted = max(QUIETEST, min(LOUDEST, level + direction * STEP if percent is None else percent / 100))
        if percent is None and abs(wanted - level) < 0.01:
            return Refusal(f"{'Lauter' if direction > 0 else 'Leiser'} geht es nicht.", "GRENZE ERREICHT")
        await self.m.set_pod_entity(pod, "media_player", SPEAKER_NAME, "volume_set", volume_level=round(wanted, 2))
        return CONFIRMED

    def player(self, pod: str) -> str | None:
        """Released player that plays in the room of the device: "lauter" is then about the music."""
        area = self.c.verify_origin(pod)
        playing = [entity_id for entity_id in self.c.entities_of("media_player", area)
                   if self.c.hass.states.get(entity_id).state == "playing" and self.c.permitted(pod, entity_id)]
        return playing[0] if len(playing) == 1 else None
