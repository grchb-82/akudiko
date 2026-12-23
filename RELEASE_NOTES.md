# DODENA AKUDIKO — Desktop 0.1.15 / Integration 0.1.2

## Display
- Introduce display-centered curved bands, tangential horizontal headers and matching radial touch targets.
- Provide five swipeable pages: clock, room climate, microphone diagnostics, alarm schedules and anchor diagnostics.
- Add state-driven startup, voice, authorization, denial, connection, red alert, yellow alert and ringing alarm views.

## Alarms
- Configure three alarm schedules with one-time or weekday repetition, independent Pod/Beacon modes, five-minute snooze and escalating dedicated alarm audio.
- Route beacon alarms only to eligible, explicitly authorized destination pods after a calibrated, conservative position estimate; use the local pod when routing cannot be confirmed.
- Broadcast house alert levels and activate configured corridor lighting upon smoke detection.

## Permissions and anchors
- Add short-lived, single-use administrator authorization codes, scoped temporary grants and immediate revocation.
- Register consented beacons and use the Raspberry Pi's configured Home Assistant Bluetooth source as an additional measurement anchor.
- Display current RSSI, averaged RSSI, sample age, beacon registration data and calibrated approximate distance.

## Configuration
Merge the source update into the existing ESPHome and Home Assistant directories. Keep device profiles, private assets and credentials. Configure beacon registrations, anchor coordinates, smoke sources and corridor lights in the integration options. Authorization redemption uses the authenticated local HA administrator interface. Optional red/yellow audio substitutions accept locally supplied WAV assets. The supplementary house alarm does not replace independent smoke alarms.
