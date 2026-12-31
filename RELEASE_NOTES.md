# DODENA AKUDIKO 0.7.11

## Fixed
- While one AKUDIKO learns the doorbell, the others no longer count the ringing as too often and no longer show "PAUSIERT".

## New
- **Learn the doorbell once.** An AKUDIKO that has learnt the doorbell hands its pattern to all others. The page "Klingel anlernen" shows "VERTEILT" or "EIGENES MUSTER". An AKUDIKO that learns the doorbell itself always uses its own pattern, which can be deleted on the same page.
- **Who listens, who reports.** The options "Haustürklingel: Zuhören und Melden" say which AKUDIKOs listen for the doorbell and which show the picture and play the sound. The page also lists the last ringings and the AKUDIKOs that have heard them.
- **Fewer false alarms.** Choose how many AKUDIKOs have to hear a ringing: one, two or more, or "Automatisch", where one is enough if it has no doubt. Somebody who rings again within a minute is always reported.
- **"FALSCH" below the picture.** If it was not the doorbell, touch "FALSCH" or say "Das war nicht die Klingel". The AKUDIKOs that were mistaken keep the sound as a counterexample, up to eight each. A sound that is too much like the doorbell is not kept, and the display says "ZU ÄHNLICH".
- **Quiet time for the doorbell.** For a chosen period, each AKUDIKO shows nothing, only the picture, or the picture with a quieter sound. A higher number of AKUDIKOs can be required for this time.
- **Briefing of the day.** "Tagesbriefing" or "Was steht heute an?" tells the date, weather and warnings, appointments, duties and due tasks, the next connection, and for children their learning time and open tasks. Contents and calendars are set per person. What is personal is told only if the beacon of this person is the closest one.
- **By itself in the morning.** If switched on, the briefing starts once a day after the alarm clock was switched off, or when the beacon of the person moves. It does not start by itself in night mode.
- **Bottlenecks first.** Overlapping appointments, too little time for the way, a cancelled connection, an exam tomorrow with open tasks and similar are named at the beginning, three at most.
- **Cancelled lessons.** AKUDIKO finds the integration behind the timetable that is set in MATHEMARCH and reads cancelled lessons from WebUntis and Schulmanager Online, or from the title of the event. Children hear every cancelled lesson, parents a later beginning or an earlier end. "Fällt heute was aus?" asks for it directly.

## Changed
- The doorbell is compared by spectrum, course of the loudness and rhythm. All five ringings decide how much deviation is usual.
- The event "AKUDIKO Klingel" has the additional type `unsure` for a sound that was only similar.
- "Was steht heute an?" starts the briefing. All other questions about appointments are answered from the calendar.

## Removed
- The switch "AKUDIKO Klingel erkennen". The options of the integration replace it.

## Upgrade notes
1. Update the integration and restart Home Assistant.
2. Install the firmware on every AKUDIKO.
3. A doorbell that was learnt before keeps working and is handed to the others. Learn it again once to compare the course of the loudness and the rhythm as well.
4. Delete the switch "AKUDIKO Klingel erkennen" in Home Assistant if it is still listed there.
