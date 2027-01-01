# fix: set only the named heating preset, understand misheard device names

- Fix: understand "Schlafmodus" and "Nachtmodus", and never set another preset than the one that was named
- Fix: carry out "Heizung an, Schlafmodus", "Voreinstellung Schlaf" and "Thermostat, Modus Schlaf" without the language model
- Fix: start the radio at the named volume with "Radio an, 15 Prozent", and reject operations that the language model invents
- Fix: never answer a question with the confirmation tone alone
- Fix: understand "Tag is briefing" as "Tagesbriefing"
- Answer "Welche Temperatur?" for the room without the language model
- Answer whether a device can be reached, and which devices cannot
- Recognize misheard device names, more generously in the own room and for names that exist once; ask before switching
