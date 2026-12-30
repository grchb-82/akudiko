# DODENA AKUDIKO 0.7.10

## New
- **The doorbell sounds everywhere.** When an AKUDIKO hears the doorbell, all others play a sound twice, together with the note "ES KLINGELT" and the picture of the camera. An AKUDIKO that has heard the doorbell itself stays silent.
- **Three sounds to choose from.** The default is the ring tone of a call, which needs no further setup. When the doorbell is learnt, the AKUDIKO also records it and offers the recording as the sound: listen with "HÖREN", then "JA" or "NEIN". An own audio file can be chosen in the options under "Haustürklingel".
- **Set per AKUDIKO.** The switch "AKUDIKO Klingelton" turns the sound off, "Klingelton Lautstaerke" sets its volume. It stays silent in night mode, during a talk or a call and while an alarm sounds.
- **Correcting wrong distances.** The README describes what to do if a single AKUDIKO or anchor shows distances that are too long or too short, with a table for the correction.

## Changed
- Somebody who rings again is noticed as soon as the sounds are over. The picture of the camera stays on the display meanwhile.
- While an AKUDIKO learns the doorbell, the others do not react to it.

## Upgrade notes
1. Update the integration and restart Home Assistant.
2. Install the firmware on every AKUDIKO.
3. For a recording as the sound, learn the doorbell again once.
