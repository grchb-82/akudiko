# DODENA AKUDIKO — Desktop 0.1.22 / Integration 0.1.8

## Fixes
- **"Licht an" was rejected:** The voice assistant did not know the room of the pod. Commands without a room now apply to the room of the pod that was asked, and "Licht an" switches all released lights there.
- **Several devices in one sentence:** Only the first command was carried out and the others were rejected. They are now carried out one after another.
- **Silent announcements:** An announcement through the Assist voice of a pod was not audible after a rejected request.

## Confirmation tone
- Successful commands are confirmed with a short tone instead of a spoken reply. Questions are still answered aloud.
- New setting "Bestaetigungston Lautstaerke" on each pod. 0 % turns the tone off.
- The tone can be replaced with the substitution `confirm_sound` (WAV, 16 kHz, mono, 16 bit).

## Voice control
- "Wo ist Anna?" is answered with the room of her beacon. Without reception the answer is home, the name of the zone, or away.
- "Zeige mir, wo Anna ist" opens the location page with her beacon.
- Information is given only about persons whose beacon is released for the location page, and only on pods with a released location page.
- Pages open only when explicitly requested, for example "zeige mir die Uhrzeit". "Wie spät ist es?" is answered aloud.

## Upgrade notes
- Install on top of Integration 0.1.7 and restart Home Assistant. Then update the firmware of the pods. Pods with Desktop 0.1.21 keep confirming aloud until they are updated.
- Remove own instructions about confirmations from the system prompt of the conversation agent, for example "briefly confirm the action taken". Otherwise the pod may speak instead of playing the tone.
- The conversation agent receives the name and location of a person who is asked about.
