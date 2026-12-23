# DODENA AKUDIKO — Desktop 0.1.16 / Integration 0.1.3

## Fixes
- **Wake word:** Loud noise could reduce the microphone gain permanently until the next restart, so the wake word was no longer recognised. Automatic gain now ignores single peaks, stays at 36 dB or above and recovers to 48 dB in calm periods. The wake word audio buffer is now 300 ms.
- **Anchor status:** The anchor view no longer remains at "not calibrated". The status reaches the pod reliably and depends only on survey and calibration data, not on current reception. It names the next missing step.
- **Authorization status and beacon alarms:** Status messages and alarm routing now work with pod entities that have not been used since the last restart.
- **Beacon registration:** Editing a beacon keeps its existing values, including the calibration. Input errors are shown at the affected field.

## Beacons
- Register beacons in the integration only. The integration transfers them to all pods, including after a pod restart. No MAC address or additional package is required in ESPHome.
- Each pod measures up to ten registered beacons. Other Bluetooth devices are neither stored nor reported.
- Calibrate a beacon with the new option "Calibrate beacon at 1 m".

## Display
- New angle frame for clock, microphone, alarm, anchor and event views, with a red or yellow palette for house alerts.
- New double angle frame for room climate with large minus and plus buttons.
- The clock view shows weekday, date and the next alarm. The alarm view shows the active weekdays.
- The left segment turns red and names the missing connection.

## Upgrade notes
- Update firmware and integration together.
- Remove `ble_anchor`, `akudiko_beacon_mac` and `akudiko_beacon_label` from the device profile if present.
- Beacon measurement is on by default and starts once a beacon with consent is registered. Use the switch "AKUDIKO Anker Messung" to turn it off.
- Calibrate existing beacons again if their reference level was not measured.
- The entities "AKUDIKO Anker RSSI" and "AKUDIKO Anker Beacon-ID" are no longer provided and can be deleted in Home Assistant.
- The Antonio typeface is downloaded from Google Fonts during compilation. Set `display_font` to a local TTF file for offline builds.
