# DODENA AKUDIKO — Integration 0.3.6

## Fixed
- **Vocabulary is part of the learning tasks.** "Was muss Lukas heute lernen?" and the learning plan on the display now contain the phase6 cards that DODENA MATHEMARCH has assigned for today, separately for each collection.
- **Questions about the past are no longer refused because of their period.** "War die Haustür heute schon auf?" and "War die Haustür gestern auf?" now work however the language model writes the period.
- **Brightness and color of lamps can be set by voice.** Examples: "Licht auf 50 Prozent", "Licht heller", "Licht rot", "Mach das Licht in der Küche warmweiß". For a whole room no language model is needed. Lamps that cannot do it stay as they are, and the display names the reason if no lamp can.

## New
- **Reminders by voice.** "Erinnere mich in 20 Minuten an die Pizza", "Erinnere mich morgen um 8 Uhr an den Müll", "Sag mir Bescheid, wenn die Haustür aufgeht" or "Erinnere mich an das Paket, wenn ich nach Hause komme".
- The announcement comes once, at the AKUDIKO closest to you. It waits while you are away and survives a restart of Home Assistant.
- "Welche Erinnerungen habe ich?" and "Lösche die Erinnerung an die Pizza" manage your own reminders.

## Upgrade notes
- Update the integration and restart Home Assistant. Devices with firmware 0.3.5 do not need to be flashed.
- Install DODENA MATHEMARCH 0.2.3 for the vocabulary.
- Conditions ("wenn …") need a language model and released devices. The confirmation names what AKUDIKO really waits for.
- Reminders announce their text to everybody in the room. They cannot repeat.
