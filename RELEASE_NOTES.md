# DODENA AKUDIKO — Desktop 0.1.19 / Integration 0.1.4

## Fixes
- **Error tone:** The denial tone was far too loud, because it used the speaker volume. It now has its own volume with a quiet default.
- **Alarm clock:** The first minutes were practically silent. The alarm now starts at an audible level and reaches the configured volume after 90 seconds.
- **Muted speaker:** The alarm clock and house alerts sound even if the speaker is muted or turned down.
- **Speaker volume:** Alarm tones no longer change the volume of the media that follows.

## Volume controls
- Separate controls for readiness tone, error tone, test tone, alarm clock, yellow alert and red alert.
- The scale follows perceived loudness: half the value sounds about half as loud.
- Alarm clock and alerts have a minimum and cannot be turned off by volume.

## Location view
- New sixth page with a rotating 3D cube or a deck list for decks -1 to 3, a map and a zoom.
- Shows deck, room, receiving anchors and a measured position with its estimated deviation. Approximations are marked as such.
- Rooms, decks and permissions are configured in the integration. Pods and beacons must both be enabled for the view.
- Locations are sent only while the page is open and are not stored in Home Assistant's history.

## iBeacon
- Beacons can be registered by UUID, major and minor in addition to the BLE MAC, also for the Raspberry Pi anchor.
- Suitable for transmitters with a changing MAC, such as the Home Assistant app for Android.

## Upgrade notes
- Install on top of Desktop 0.1.18 / Integration 0.1.3. Update the firmware and the integration together.
- The readiness tone volume is converted to the new scale once. Its displayed value changes, its loudness stays about the same.
- For the location view, choose the deck and enable the view for each pod, enable each beacon, and enter the rooms. See section 9 of the README.
- Position measurement needs three anchors with coordinates on the same deck and a calibrated beacon.
