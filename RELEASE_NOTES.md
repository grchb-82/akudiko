# DODENA AKUDIKO 0.7.9

## Fixed
- **No more "AKUDIKO_DENIED".** Internal markers are never read aloud, whatever happened before.
- **AKUDIKO stops listening.** After an answer the microphone stays closed. It only opens without a wake word if AKUDIKO asks something itself, at most twice in a row. Offers such as "Kann ich noch etwas tun?" do not count.
- **The volume stays as it is.** "Lauter" and "Leiser" change the voice of AKUDIKO only after the wake word, so a talk in the room no longer turns it down.
- **Clear answers about buses and trains.** Such questions no longer reach the language model, which could only guess. If the destination is missing, AKUDIKO asks "Wohin möchtest du fahren?" and the name of the place is enough. If the search is switched off, it says so.
- **Room and position belong together.** The dot on the map always lies in the room that is named.

## New
- **Location with all anchors.** Deck, room and position are computed together from every anchor that receives the beacon, also from those on other decks. Their heights and the loss of the ceilings count. This helps most on decks with a single anchor. A room is marked as uncertain if other rooms together are more likely.
- **Loss of the ceilings.** The new option "Deckendämpfung für die Ortung" holds the value for the house, 8 dB by default. A room can have its own value for its floor, for example a tiled bathroom. Both are also available in the action `dodena_akudiko.set_plan` as `floor_loss`.
- **Lines to the anchors.** The dashboard card draws dotted lines from a beacon to the anchors its position comes from, in the 3D view across the decks. The 3D view now shows all anchors.
- **Travel time.** Every connection is told with its travel time and the number of changes. "Wie lange dauert die Fahrt nach Neustadt?" and "Wie lange dauert das?" work as well.
- **The whole picture at the door.** When somebody rings, the camera picture appears across the full width of the display in its own proportions. A tap changes to the section that fills the display, "OK" closes the view. All designs are supported.

## Changed
- The switch "AKUDIKO Unterhaltung" is gone.

## Upgrade notes
1. Update the integration, restart Home Assistant and reload dashboards in the browser once.
2. Install the firmware on every AKUDIKO.
3. Enter the loss of your ceilings in the options. The README lists typical values.
4. Enter all rooms of the house, also those without an anchor, because only entered rooms are considered.
5. Calibrate every beacon once; without it, rooms stay marked as uncertain.
