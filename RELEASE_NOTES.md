# DODENA AKUDIKO — Firmware 0.1.28, Integration 0.1.14

## Fixes
- A request about light never switches on a plain switch, such as a fan heater. A room without a light now gets a spoken answer.
- The display lamps of AKUDIKO devices no longer count as room lights.
- Plugs and switches shown as a light are switched like any lamp, without an individual release.

## New
- Voice activity detection: the wake word only counts while somebody is speaking.
- Spoken answers, settings and displays say "AKUDIKO" instead of "Pod".

## Upgrade notes
- Update the integration and flash all devices.
- The alarm mode option "Pod" is now "AKUDIKO". Adjust automations that set it.
- Lamps on plugs need to be shown as a light in Home Assistant. Block heating devices in AKUDIKO.
