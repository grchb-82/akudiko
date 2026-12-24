# DODENA AKUDIKO — Desktop 0.1.23 / Integration 0.1.9

## Fixes
- **Alarm clock silent on the same day:** An alarm that had already rung did not ring again until the next day, even if it was set to a new time. It now rings at every newly set time.
- **Quiet start of the alarm:** The alarm starts at half of the volume that is set and reaches the full volume after 30 seconds.

## Alarm clock
- New alarm tone.
- Swipe up or down on the hours to change the hours, and on the minutes to change the minutes. The new time is shown while swiping and stored on release.

## Clock
- Swipe up or down to switch between time and stardate. The pod remembers the selection.
- The stardate consists of the last two digits of the year and the elapsed share of the year from 0 to 999.9.

## Faster light commands
- New conversation agent "AKUDIKO". It carries out sentences such as "Licht an", "Licht aus" or "Licht in der Küche aus" at once, without the language model.
- All other sentences, and all requests that do not come from a pod, are passed to the language model that is selected in the options.

## Upgrade notes
- Install on top of Desktop 0.1.22 / Integration 0.1.8. Restart Home Assistant, then update the firmware of the pods.
- To use the faster light commands, select the language model under "Voice assistant and language model" in the options of the integration. Then select "AKUDIKO" as conversation agent of the assistant used by the pods. Without this step everything works as before.
