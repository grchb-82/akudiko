# DODENA AKUDIKO 0.7.8

## Fixed
- **Lists of rooms and anchors are accepted.** The editor of Home Assistant reads an unquoted `y` as "yes", so the action `dodena_akudiko.set_plan` refused every row. `y` now works with and without quotation marks.
- **Clear messages.** If a row is incomplete, the message names the missing fields.

## New
- **Conversations.** After a spoken answer AKUDIKO listens for about five more seconds, so the next question needs no wake word. Silence, a tap, "Danke" or "Stopp" ends the conversation. The switch "AKUDIKO Unterhaltung" turns this off for each device.
- **Angled rooms.** Several rows with the same area form one room, drawn without lines between its parts on the display and on the dashboard card.
- **Parts of a building.** Rooms and anchors have the field "Gebäudeteil", for example "Garage" or "Westflügel". Only anchors of the same part are used for a position. The map shows the main house, so an outbuilding does not shrink it.
- **Faster location.** Every AKUDIKO measures beacons every 10 seconds instead of every 30. On battery it stays at 30 seconds.
- **MIT license.** The source code is now licensed under MIT; see the README for the parts with their own terms.

## Upgrade notes
1. Update the integration, restart Home Assistant and reload dashboards in the browser once.
2. Install the firmware on every AKUDIKO.
3. Optional: exclude the entities "AKUDIKO Anker Messwerte" from the recorder, because they now change more often. The README shows the entry.
4. Install DODENA ANGIRA 0.3.0 and DODENA ZIGARIA 0.4.0 to let these anchors listen almost without a pause.
