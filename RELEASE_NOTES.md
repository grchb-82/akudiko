# DODENA AKUDIKO — Integration 0.1.7

## Fixes
- **Location page stuck at "WARTE AUF HA":** The pod now names the reason. "NICHT EINGETRAGEN": the pod is not registered in the integration. "RAUM PRÜFEN": its area differs between Home Assistant and the integration, is not classified, or contains more than one pod. "POD AKTUALISIEREN": the firmware is older than 0.1.21.

## Uncertain locations
- The room of the closest pod is now named even if that pod is more than about 4 m away or the beacon is not calibrated.
- Such a room is marked: "Küche (unsicher)" in the device tracker, "KÜCHE?" on the pod, and "vermutlich" in spoken answers.
- A change between certain and uncertain applies to the device tracker after 30 seconds.
- New attribute `unsure` on the device tracker. The attribute `room` holds the plain room name.

## Upgrade notes
- Install on top of Integration 0.1.6: copy `custom_components/dodena_akudiko` and restart Home Assistant. The location page requires Desktop 0.1.21 on the pod.
- Check automations that compare the state of a tracker or person with a room name: an uncertain room carries the suffix " (unsicher)". Use the attributes `room` and `unsure` of the device tracker instead.
- Calibrate each beacon ("Beacon in 1 m Abstand kalibrieren"), otherwise its room is always marked as uncertain.
