# DODENA AKUDIKO — Firmware 0.2.3, Integration 0.2.3

## Fixes
- The beginning of a sentence is no longer lost. The microphone opens halfway through the readiness tone and is running when the tone ends. "ICH HÖRE ZU" appears at that moment; before that the display shows "MOMENT".
- With the readiness tone set to 0 %, the microphone stays open after the wake word.
- "ABGELEHNT" and the denial tone appear only if the whole request failed. A wrong first attempt of the language model no longer hides a successful second one.
- A request that was refused is no longer confirmed as done.
- If speech recognition, the language model or the connection fails, the display shows "SPRACHDIENST GESTÖRT". If no speech was recognised, it shows "NICHT VERSTANDEN".
- If two devices hear the wake word at the same time, the second one stays silent.
- "Heizung an" and "Heizung aus" switch a released plug that is named after a heater if the room has no thermostat.

## New
- More sentences about the heating work without the language model, for example "Heizung Schlafzimmer aus", "Schlafzimmerheizung an", "Kannst du die Heizung ausmachen" and "Heizung auf 21".

## Upgrade notes
- Update the integration first and restart Home Assistant, then flash the devices.
- The firmware now uses microphone and speaker at the same time. Flash one device first and try the wake word, a spoken answer, a call and the alarm clock before you update the others.
- Copy your private sounds and wake word models again if they were replaced.
- Release only heaters that may be switched on without supervision.
- Delete the folder `akudiko/` in the root of the repository if it exists. The firmware is in `esphome/akudiko/`.
