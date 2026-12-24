# DODENA AKUDIKO — Desktop 0.1.24 / Integration 0.1.10

## Fixes
- **"Licht an" and "Licht aus" were rejected:** Light groups, including Philips Hue rooms, were always blocked. They can now be used after an individual release, provided that every light of the group is in a room that is open to the pod.
- **Reason instead of a tone:** If no light of a room can be switched, the pod says why, for example "Deckenlampe ist in AKUDIKO nicht freigegeben." The entity IDs are written to the Home Assistant log.
- **Only one alarm on the clock page:** The page shows the number of the next alarm. If several alarms are active, the segment below "WLAN" shows for example "1/3" and switches to the next one when tapped. After 30 seconds the next alarm is shown again.

## Alarm clocks by voice
- "Stelle Wecker 1 auf 20:25" sets the time and switches the alarm on. "Wecker 1 aus" switches it off.
- "Stelle einen Wecker auf 7 Uhr" uses the first alarm that is switched off and names it.
- The weekdays of an alarm are not changed. If it does not ring within 24 hours because of them, the pod names the day.

## Thermostat
- The bottom left segment of the room climate page shows "AN" or "AUS" and switches the thermostat. Switching on restores the previous mode.

## Upgrade notes
- Install on top of Desktop 0.1.23 / Integration 0.1.9. Restart Home Assistant, then update the firmware of the pods.
- Light groups must be listed under "Freigegebene Einzelentitäten". The group and all of its lights need an area.
- The fast voice commands require "AKUDIKO" as conversation agent of the assistant used by the pods.
- Thermostats without the mode "off" cannot be switched off. Whether frost protection remains active while switched off depends on the device.
