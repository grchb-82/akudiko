# DODENA AKUDIKO — Firmware 0.6.2, Integration 0.6.2

## Fixed
- **Helpers by name.** "Wer hat Mülldienst?" is answered from the helper with this name or alias. The same goes for "Wer ist mit der Spülmaschine dran?".
- **Singular and plural.** "Tablette" and "Tabletten" count as the same word, so no helper is left out of an answer.
- **The right place.** Questions about duties no longer end up in the calendar or at the robot vacuum.
- **No premature "Dazu habe ich keine Daten."** The language model first has to look into the released entities.
- **Misheard wake word.** A mere greeting such as "Hi, Joe Rose" is shown as "NICHT VERSTANDEN" instead of being answered.
- **Energy dashboard.** Electricity, gas, water, solar panels, battery and single devices can be asked for: consumption, costs, comparisons, the largest consumers and the present power.

## New
- **Firmware from GitHub.** ESPHome loads the firmware itself. Copying the folder is no longer necessary.
- **Updates in Home Assistant.** Every AKUDIKO shows when a new firmware is available. It is only installed when you press the button.

## Upgrade notes
- Update the integration first and restart Home Assistant.
- Replace the section `packages:` in every device profile as shown in `esphome/akudiko-wohnzimmer.yaml`, then install once with ESPHome. Keep `wake.wav`, `test-tone.wav` and the models for "Computer" in `akudiko/assets/` of the ESPHome directory.
- The button for updates needs the ESPHome add-on in Home Assistant. The first firmware that is offered there is 0.6.3.
- The energy dashboard can be asked by everybody at an AKUDIKO. Switch it off in the options under "Energiedashboard" if you do not want this. Devices in private quarters are only named there.
