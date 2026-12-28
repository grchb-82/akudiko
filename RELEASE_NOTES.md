# DODENA AKUDIKO — Integration 0.6.3

## Fixed
- **Older firmware.** If an AKUDIKO does not know a page yet, for example "Kamera", it says that it needs a newer firmware.
- **"Zeige mir."** If the end of the sentence is missing, AKUDIKO asks "Was soll ich zeigen?" and listens again.
- **Misheard questions.** "Dann wird der Hausmüll abgeholt" is understood as "Wann wird der Hausmüll abgeholt?".
- **Entity IDs with umlauts.** If the language model writes `waschmaschine_läuft` instead of `waschmaschine_lauft`, AKUDIKO finds the right entity at once.

## New
- **Lamps by name.** "Stehlampe an" or "Schalte die Stehlampe im Büro aus" switches this lamp directly, without the language model. Names and aliases from Home Assistant count. The lamp in the room of the AKUDIKO comes first.
- **Last actions.** Ask "Was hast du als letztes geschaltet?", "Was hast du zuletzt alles geschaltet?" or "Was habe ich als letztes gefragt?". Every AKUDIKO remembers this for twelve hours, until Home Assistant restarts. Questions about personal values and devices in the private quarters of others are not remembered.

## Upgrade notes
- Update the integration and restart Home Assistant. This version contains no new firmware.
