# DODENA AKUDIKO — Firmware 0.2.0, Integration 0.2.0

## Fixes
- Calls: a short loss of the connection no longer ends a call. The display shows "SUCHE VERBINDUNG", the call ends after 20 seconds without reception.
- Calls: speech is encrypted by the processor instead of the crypto unit, whose transfer waits without a time limit.
- Calls: the new sensor "AKUDIKO Anruf Diagnose" states reason, duration, packets and pauses of the last call. "AKUDIKO Neustart Grund" states why the device restarted.
- Display: uses the mipi_spi driver, as ili9xxx will be removed in ESPHome 2027.5.0.

## New
- Red alert by voice: "Computer, roter Alarm" and "Alarm beenden". Only accepted if the beacon closest to the device belongs to the captain or Number One. During an alert, tap the display to speak.
- Settings menu on the about page: speech volume, alarm clock volume, brightness, wake word language, detection threshold and the visible pages. The anchor page and the microphone test are available again.
- Official warnings: a page for the NINA integration. A new warning opens it once on all devices and plays a tone. The lowest announced severity can be selected.
- Learning plan: a page for DODENA MATHEMARCH with learning time, open tasks and the next exam of each child, without grades.
- Dashboard cards: "AKUDIKO Status" and "AKUDIKO Ortung". Locations are sent to administrators and selected users only.
- Battery charge in percent.
- Night mode lowers readiness, confirmation, rejection and button tones to 10 % of their volume (adjustable).
- Wake word: averaged over seven steps instead of five; the log names the model that responded.

## Upgrade notes
- Update the integration first, restart Home Assistant, then flash all devices. The call fixes only take effect if both devices are updated.
- Select the beacons of the captain and Number One in the AKUDIKO options. Until then no red alert is accepted by voice.
- Check colours and orientation of the display after flashing.
- Reload the browser page once to find the dashboard cards.
- Copy your private sounds and wake word models again if the package replaced them.
