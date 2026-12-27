# DODENA AKUDIKO — Firmware 0.6.0, Integration 0.6.0

## New
- **It helps instead of refusing.** Remarks like "Mir ist kalt" or "Es ist zu dunkel hier" are understood as wishes. If something is unclear, AKUDIKO asks a short question and listens again without the wake word.
- **The whole house.** Questions such as "Sind noch Fenster offen?" cover all permitted rooms. Commands work for "überall", for a floor, and for "oben" and "unten".
- **It keeps the thread.** "Und jetzt wieder aus" or "Mach es heller" refer to the room of the sentence before.
- **Misheard names.** Rooms and devices are found even if their names were not recognized exactly.
- **More devices.** Blinds, television and music, fans, scenes, shopping and to-do lists, spoken weather, and the volume of AKUDIKO itself.
- **Helpers with a meaning.** Describe what "on" and "off" stand for, for example whether a tablet was taken. AKUDIKO answers in these words, tells since when, and enters it as done after you have confirmed.
- **The beacon that moves.** If a person has several beacons, only the one that has moved last counts. A watch on its charger no longer stands for its owner.
- **Last known room.** A beacon that falls silent keeps its last room with the time since then, on the display, in answers and on the dashboard card.
- **iPhones ready at once.** After the pairing, the device asks whether to show the place and whether to share the room with Home Assistant.

## Fixed
- "Wurde …", "Hab ich …" and "Sag mir …" are recognized as questions. They no longer end with "NICHT VERSTANDEN" if there is no data.

## Upgrade notes
- Update the integration, restart Home Assistant and flash all devices.
- Release the new device types in the options under "Entitäten freigeben". Scenes have to be released one by one. Garage doors, gates and locks are never moved by voice.
- For a question, the language model receives the states of the released entities of all permitted rooms.
- The device tracker of a beacon that lies still reports "unknown" while another beacon of the same person counts. A silent beacon stays in its last room as long as another tracker of the person reports "home". Check automations that rely on this.
