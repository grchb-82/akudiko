# DODENA AKUDIKO — Desktop 0.1.20 / Integration 0.1.5

## Fixes
- **Boot animation:** Runs smoothly instead of stuttering and no longer blocks other tasks while starting.
- **Pod setup:** A rejected temperature sensor or thermostat now shows the reason at its field, for example a missing area or release. Entered values stay in the form.

## Weather and about page
- New weather page with current conditions, the next five hours and tomorrow. Works with every weather entity that offers hourly and daily forecasts, such as Open-Meteo.
- New about page with the DODENA symbol, firmware version and ESPHome version.

## Voice control
- "Computer, zeige mir die Ortung" or "zeige mir die Temperatur" opens the page on the pod that was asked.
- The page is also available as the select entity "AKUDIKO Bildschirm" for automations.

## Beacons and persons
- Optional device tracker per beacon. Its state is the room, and it can be assigned to a person in Home Assistant.
- The location page shows the person's name at the estimated position.

## Location page
- Swipe up or down in the deck list and on the map to change the deck.
- New button at the bottom left steps through the beacons.

## Entities
- Helpers, templates and other entities without a device can be released individually. They need an area and a unique ID.
- Voice control supports toggles, dropdowns and number values in addition to lights, switches and thermostats.
- Groups, scripts, scenes and automations remain blocked.

## Upgrade notes
- Install on top of Desktop 0.1.19 / Integration 0.1.4. Update the firmware and the integration together, including the `translations` folder.
- Choose the weather entity under "Weather source for the pods" in the integration options.
- Enable the device tracker in each beacon's settings, then add it to the person under Settings → People.
- A person with such a tracker reports the room instead of "home". Adjust automations that compare the state with "home"; the person still counts as being in the home zone.
