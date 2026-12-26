# DODENA AKUDIKO — Firmware 0.3.1, Integration 0.3.1

## Fixes
- "Wo ist der Captain?" works, as well as "Commander" and "Nummer 1". Calls accept the titles, too.
- If speech recognition understands something similar to "Roter Alarm", for example "Roter Lauch", AKUDIKO asks "Roten Alarm auslösen?". Only the captain and the first officer are asked, and only a clear "Ja" starts the alert.
- Sentences without a meaning lead to "NICHT VERSTANDEN" instead of "Dazu habe ich keine Daten."

## New
- **Alarm clock by voice:** the wake word works in the pauses between the tones. "Stopp" or "Wecker aus" ends the ringing, "Noch fünf Minuten" snoozes. The pauses are now four seconds long.
- **Reminders:** appointments are announced 15 minutes in advance at the device next to the person concerned, whole-day appointments on the evening before. If nobody is near or night mode is on, the display shows them instead. The lead time can be set for each calendar. The title of personal appointments is never mentioned.
- **Wake word "Okay Akudiko"** in parallel with "Computer". The model lies in Home Assistant and is transferred to all devices without flashing.
- **Training page** in the settings of the device: twenty recordings for the training of the wake word, and a test that suggests a threshold.

## Upgrade notes
- Update the integration first and restart Home Assistant, then flash the devices.
- Reminders are active for all selected calendars after the update. Change or disable them in the AKUDIKO options under "Calendar reminders".
- "Okay Akudiko" requires a model: create it on microwakeword.com and copy it as `okay_akudiko.json` with its model file to `/config/dodena_akudiko/`. Until then, "Computer" stays active.
- Record voices only with the consent of the persons. The recordings are part of the Home Assistant backups.
- Copy your private sounds and wake word models again if they were replaced.
- Delete the folder `akudiko/` in the root of the repository if it exists. The firmware is in `esphome/akudiko/`.
