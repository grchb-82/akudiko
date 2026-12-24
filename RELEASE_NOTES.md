# DODENA AKUDIKO — Integration 0.1.11

## Further anchors
- Other ESPHome devices can now act as anchors. The DODENA Smart Scale supports this from version 0.2.0.
- New option "Further anchor (e.g. scale)" with area, deck, coordinates and signal correction.
- An anchor receives the list of registered beacons and reports only their signal strength. It takes no voice commands and no alarms.
- An anchor names its room for the device tracker, the location page and answers to "Wo ist …?".

## Upgrade notes
- Install on top of Integration 0.1.10: copy `custom_components/dodena_akudiko` and restart Home Assistant.
- Add the scale under "Further anchor (e.g. scale)" in the options of the integration.
