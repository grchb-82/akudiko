# DODENA AKUDIKO 0.7.17

## New
- **Charge on the clock.** While a device runs on its battery, the LCARS clocks show an own segment with four cells and the percentage; the clock with hours above minutes shows the percentage only. From 20 % on it is red. "Reduktion" has a small battery next to the date, and in the digital clock of "Vierkreis" the four circles show the charge in quarters. With a power supply nothing is shown.
- **Two AKUDIKOs in one room.** An area can now have two devices. "Licht an" applies to this room on both of them.
- **The nearer one answers.** If both hear "Hey Akudiko", they compare how loud it was. The noise before the word and the gain of the microphones are taken out. Only the nearer device plays its tone and listens. If both have heard it alike, the one that receives the nearest beacon best answers. A device that plays the radio always answers, because it mutes the radio for that, and "Radio aus" works on both.
- **Official warnings** are read aloud once in every room, not by each device.
- **Voice with moods.** The new speech output "AKUDIKO" passes every text on to Piper and chooses the speaker of the voice `de_DE-thorsten_emotional-medium`: sleepy if the sleep score is below 50, otherwise neutral.

## Upgrade notes
1. Update the integration and restart Home Assistant.
2. Install the firmware 0.7.17 on every AKUDIKO.
3. For the voice with moods choose "AKUDIKO" as text-to-speech of the assistant of the AKUDIKOs, and the voice `thorsten_emotional`.
4. The board does not tell whether a power supply is connected. The charge appears as soon as the voltage has dropped below 4.08 V, and while charging it stays until the battery is almost full.
