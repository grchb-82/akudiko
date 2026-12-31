# DODENA AKUDIKO 0.7.12

## Fixed
- An AKUDIKO in private mode no longer counts as a listener for the doorbell. If two AKUDIKOs had to hear a ringing, it could be missed.
- The voice log now says why a spoken authorization code was refused, for example because the first name does not belong to the closest beacon. It never contains anything that was said.

## New
- **Walls for the location.** Enter walls, doors and chimneys under "Wände, Türen und Kamine als Liste" or with the action `dodena_akudiko.set_plan`. AKUDIKO then knows what weakens a beacon on its way to every anchor. This helps most in corridors and in small rooms next to large ones. Brick, drywall, concrete, windows, doors and chimneys have usual values; every wall can have its own.
- **Tiled rooms.** A room can have the value `tiles`, 1 for tiles up to the ceiling and 0.5 for half of the height.
- **Doorbell per AKUDIKO.** Tick picture, quiet sound and loud sound for each AKUDIKO, in any combination, and separately for the quiet time.
- **Doorbell in night mode.** An AKUDIKO in night mode reports a ringing as chosen for the quiet time, at any hour. The picture is red and dimmed, and a dark display becomes dark again. Without a quiet time it stays silent.
- **Another loudspeaker.** "Ausgabe über" in the options of an AKUDIKO names a media player of Home Assistant for answers, the briefing and the radio. Tones, questions, alarm clock, alarms, doorbell, calls, reminders and messages stay on the device. If the player cannot be reached, the AKUDIKO speaks itself. The page "Radio" shows the name of the player and controls it.
- **Zoom into the cube.** A tap on the rotating cube shows only the part of the house with the beacon and the anchors that receive it.

## Changed
- The rotating cube shows the floor of every deck. The name of the person stands only at its position.
- The choice "Muster für die anderen" shows "Automatisch (zuerst angelernt)" instead of a dash.

## Upgrade notes
1. Update the integration and restart Home Assistant.
2. Install the firmware on every AKUDIKO.
3. The choices for the doorbell are taken over. What was chosen for the quiet time now also applies in night mode.
4. Without walls in the options, beacons are located by distance and ceilings only.
