# DODENA AKUDIKO — Firmware 0.1.26

## Night mode
- All views in the LCARS layout in dark red on black.
- Press the back button twice, or use the "Night Mode" switch in Home Assistant.
- The display dims to "Night Mode Helligkeit" (default 40 %) and returns to the previous brightness afterwards.

## Private mode
- "Private Mode" is now a switch that Home Assistant can turn on and off. Anyone who may operate it can also re-enable the microphone.

## Sounds
- Separate sounds for private mode, night mode and display off. Replace them with the substitutions `private_sound`, `night_sound` and `display_off_sound`.

## Upgrade notes
- Copy the folder `esphome/akudiko`, then flash the pods. Copy your own sound files over it again afterwards.
- Delete the old "Private Mode" binary sensor in Home Assistant.
- A single press on the back button now takes effect after about 0.4 s.
