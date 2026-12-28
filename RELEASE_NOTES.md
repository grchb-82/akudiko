# DODENA AKUDIKO 0.7.3

## Fixed
- **Alarms come through while something else is playing.** The alarm clock and the yellow alert were not heard while an endless programme such as a radio station played on "Lautsprecher". They now end anything there that has been playing for more than 20 seconds.

## New: radio
- **Page "Radio"** in all designs. START and STOPP or a tap in the middle switch the radio, WEITER or a swipe up or down changes the station, LAUTER and LEISER change only the volume of the radio. The bars follow the sound.
- **Your stations.** The options have a new entry "Radio". Stations of Radio Browser are offered if their name contains one of the search terms; the default is `SWR`. Terms can be excluded, and the search covers stations nearby or the whole country. The stations found are shown before saving. With several terms, each AKUDIKO can choose one of them under "Über → MENÜ → RADIO".
- **By voice.** "Radio an", "Spiele SWR3", "Nächster Sender", "Radio auf 30 Prozent", "Welcher Sender läuft?" and "Radio aus".
- **Good manners.** Talks, announcements, reminders, tones and calls mute the radio for a moment, alarms end it. The wake word stays active.
- **Player "Radio"** for every AKUDIKO in Home Assistant, with its own volume. A station whose stream breaks off is started again.

## Upgrade notes
1. Set up the integration "Radio Browser" in Home Assistant if it is missing.
2. Update the integration in HACS and restart Home Assistant.
3. Install the firmware on every AKUDIKO.
4. Use the player "Radio" instead of "Lautsprecher" for radio in automations and scripts.

While the radio plays, that AKUDIKO does not recognise the sound of the doorbell; other AKUDIKOs still do.
