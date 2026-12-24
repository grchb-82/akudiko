# DODENA AKUDIKO — Desktop 0.1.21 / Integration 0.1.6

## Fixes
- **Temperature sensor and thermostat:** The fields in the integration had no effect until a separate action was run. They have been removed, together with the action "Synchronise room sources". The settings on the ESPHome pod now apply, also for the plus and minus buttons on the display.
- **Beacon of the Home Assistant app for Android:** The documentation now covers the steps for a phone that is not received. A common cause is the transmit power "Ultra Low" in the app.

## Greeting
- A pod that is plugged in or restarted greets persons whose beacon is within about 2 m, for example "Guten Morgen, Geoffrey." The wording follows the time of day. There is no greeting between 23:00 and 5:00.
- Several persons are greeted together. Only the pod closest to the beacon speaks.
- New setting "Begruessung Lautstaerke" on each pod. 0 % turns the greeting off.

## Voice control
- "Zeige mir, wo ich bin" opens the location page with the speaker's own beacon. "Wo bin ich?" is answered aloud.
- The own beacon is the one closest to the pod that was asked. Voices are not recognised.

## Location page
- If a person has several beacons, only those currently received are shown. Without reception, the one received last remains available.

## Display
- The microphone test and the anchor page are hidden. Calibration and reception status remain available as the entity "AKUDIKO Anker Status".

## Upgrade notes
- Install on top of Desktop 0.1.20 / Integration 0.1.5. Update the firmware and the integration together, including the `translations` folder. The location page shows no data while only one of them is updated.
- If the temperature sensor or thermostat was entered only in the integration, enter it on the pod: "Raum Temperaturfuehler Entity-ID" and "Raum Thermostat Entity-ID", then press "Raumzuordnung uebernehmen". The thermostat must be in the same area as the pod and released in the integration.
- The greeting and the location page use the person's name once the beacon's device tracker is assigned to that person.
- For the spoken answer to "Wo bin ich?", the conversation agent receives the name, room and deck of the person closest to the pod.
