# DODENA AKUDIKO — Integration 0.7.0, Firmware 0.7.0

## Fixed
- **Deleting timers.** AKUDIKO says what was deleted, for example "Timer für 12:06 Uhr gelöscht."
- **Asking for timers.** "Ist ein Timer aktiv?" and "Wie lange läuft der Timer noch?" are answered with the remaining time. "Timer aus" and "Lösche alle Timer" delete them. If several are running, AKUDIKO asks which one is meant.

## New
- **Designs "Vierkreis hell" and "Vierkreis dunkel".** Black, white and red with a ring at the edge of the display. The ring shows the minutes, the temperature with its target, the time until the alarm, hours with rain, the next appointments or the progress of learning. Choose them in the settings of the display or with "AKUDIKO Design" in Home Assistant.
- **A small surprise in the LCARS designs.** Say "Zielerfassung!" and defend the ship with phasers, torpedoes and shields, by voice or on the display. Every mission is different and harder than the last one. The language model tells the story, the best score is kept for every person, and "AKUDIKO Gefecht Lautstaerke" sets the volume of the sounds.
- **About AKUDIKO.** "Was bedeutet Akudiko?", "Wer hat dich erschaffen?" and "Was ist DODENA?" are answered directly.
- **Logo** of the integration in Home Assistant.

## Upgrade notes
1. Update the integration and restart Home Assistant.
2. Install firmware 0.7.0 on every AKUDIKO. The typeface Montserrat is downloaded during the first build.
