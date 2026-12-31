# DODENA AKUDIKO 0.7.13

## Fixed
- **Doorbell reported by mistake.** Somebody who rings twice within a minute is reported even if too few AKUDIKOs have heard it. Now this only counts if one AKUDIKO was certain both times; a sound that was merely similar no longer confirms anything.
- **No radio on AV receivers.** DLNA players refuse radio stations with an `https` address, while spoken answers worked. Home Assistant now passes the station on as MP3. The address is random, only valid for this start and only leads to this station. Other players get the station directly and only need this help if they refuse it.
- **Radio stopped without a reason.** If the chosen player does not take a station, or plays nothing for about 30 seconds, the AKUDIKO plays it itself. "FEHLER" stands next to the name of the player for a moment.
- **Players that never say "playing".** Some receivers only report "on". Their radio no longer counts as ended after 30 seconds.
- **Homework.** The date on which the school entered a homework is no longer read aloud or shown, and the subject is recognized again.

## New
- **Quieter while you talk.** If the radio plays on another player, it becomes quieter as soon as you talk to the AKUDIKO and returns to its volume after the answer. This only concerns the radio that this AKUDIKO has started, not a film or a game console. "Lauter" and "Radio auf 30 Prozent" during the dialogue apply afterwards.
- **Time of the vocabulary.** With DODENA MATHEMARCH 1.0.1, AKUDIKO adds how old the numbers are, for example "Stand 14:20 Uhr".
- **Subjects not taken.** Homework of subjects that are entered as not taken in MATHEMARCH 1.0.1 is left out.

## Changed
- The page "Radio" shows "GESTOPPT" instead of a percentage while the radio on another player is off.
- "Zuletzt gehört" in the doorbell options says who has heard a ringing and why it was not reported, for example "gehört von Bad – nicht gemeldet, 1 von 2".

## Upgrade notes
1. Update the integration and restart Home Assistant.
2. Then install the firmware on every AKUDIKO. The radio on another player only becomes quieter with the new firmware.
3. For an AV receiver, set up "DLNA Digital Media Renderer" in Home Assistant and choose its player under "Ausgabe über". Home Assistant has to be reachable with `http` in your network.
4. For current numbers of the vocabulary, also update DODENA MATHEMARCH to 1.0.1 and DODENA phase6 to 0.1.5.
