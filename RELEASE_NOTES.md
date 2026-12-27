# DODENA AKUDIKO — Firmware 0.3.8, Integration 0.3.8

## Fixed
- **New appointments are entered.** An appointment was lost if the language model changed the words of the question or prepared it twice, or if the answer was "Ja, trag ein" instead of a plain "Ja". AKUDIKO now asks the question itself and understands the usual ways to agree. The same applies to stock bookings.
- **Open learning tasks always include the vocabulary**, for example for "Gibt es noch offene Lernaufgaben?" or "Welche offenen Aufgaben hat Lukas?". AKUDIKO says so if MATHEMARCH does not provide any vocabulary.
- **Voices in calls no longer distort.** The microphone starts with a lower gain, quiet voices are raised and peaks are lowered before they are cut off.

## New
- **Volume of speech in decibels.** The display offers -27 to +12 dB in steps of 3 dB. 0 dB is the loudest level without distortion and the default. The steps above it are shown in red.
- **"Führe die Lernplanung durch"** starts the planning of DODENA MATHEMARCH, "Starte die Lernplanung für Lukas" for one child.
- **Less intrusive alarm clock.** The alarm tone sounds three times with short pauses, followed by a longer pause.
- **New standard sounds** for calls, confirmation, red alert, private mode, night mode and switching off the display. They are part of the firmware.

## Upgrade notes
- Update the integration, restart Home Assistant and flash all devices.
- After flashing, the volume of speech is set to 0 dB once on every device.
- In Home Assistant, 80 % of the speaker is 0 dB and 100 % is +12 dB. Adjust automations that set this volume.
