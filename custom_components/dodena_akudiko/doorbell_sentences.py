"""Sentences which say that nobody has rung, although AKUDIKO has reported it."""
import re

NO_BELL = re.compile(
    r"(?:nein )?(?:das war|es war|war) (?:(?:gar |doch )?(?:nicht (?:die|unsere)|keine) (?:(?:haustür|tür)?klingel|türglocke)"
    r"|(?:gar |doch )?kein klingeln)"
    r"|(?:nein )?es hat (?:doch |gar |überhaupt )*(?:nicht geklingelt|niemand geklingelt|keiner geklingelt)"
    r"|(?:nein )?(?:da|es) hat (?:gar )?(?:niemand|keiner) geklingelt")
# Only a matter of the doorbell if it has been reported just before.
WRONG = re.compile(r"(?:das war |war )?(?:ein )?(?:falsch|falscher alarm|fehlalarm)")
KEPT = "Danke, das merke ich mir."
ALIKE = "Dieses Geräusch ist der Klingel zu ähnlich. Ich merke es mir nicht, sonst überhöre ich die echte Klingel."
NOT_KEPT = "Dieses Geräusch konnte ich mir nicht merken."
NOTHING_RUNG = "In den letzten Minuten habe ich kein Klingeln gemeldet."
