# DODENA AKUDIKO — Firmware 0.6.1, Integration 0.6.1

## Fixed
- **Every person only once.** Somebody with several beacons no longer appears twice on the display and on the dashboard card.
- **The moving beacon is remembered.** After a restart of Home Assistant, the beacon that moved last still counts.
- **Since when.** Asked right after a change, AKUDIKO now also tells since when a helper has its state.

## New
- **Messages.** "Sag Anna, das Essen ist fertig" is read aloud by the AKUDIKO next to Anna. If she is not reachable, the message waits.
- **Quiet at night.** During the Night Mode only the sender is shown on the clock. The message is read aloud afterwards. It expires 24 hours after it was sent.
- **Camera page.** Live pictures of the cameras you select, in a frame or on the whole display. NÄCHSTE switches the camera, and the picture pauses after two minutes without a touch. The camera of the doorbell is included from the start.
- **Cameras by voice.** "Zeige mir die Haustür" opens the camera with this name.
- **LCARS VOY.** Two angles, one from above and one from below, in the warm colours. What applies now is highlighted in the calendar, the weather, the learning plan and the location.
- **LCARS LD.** The same layout in blue.

## Upgrade notes
- Update the integration, restart Home Assistant and flash all devices.
- Select further cameras in the options under "Kameras", and the devices that may show them. Everybody who can reach a device can see its cameras. Deselect devices there that shall not show the camera of the doorbell.
- Choose the design in the menu of the device under DESIGN, or in Home Assistant with "AKUDIKO Design".
- Messages need a registered beacon for the person they are for. Everybody in the room hears them.
