# DODENA AKUDIKO 0.7.14

## Fixed
- **Internal keys read aloud.** When a booking was to be confirmed, AKUDIKO read a long key such as `dhi:…` instead of the storage location. Such keys are never spoken any more. With DODENA Home Inventory 0.1.17 the name of the location is told, and it can also be named by voice.
- **"AKUDIKO_DENIKO".** The language model sometimes misspells one of the internal markers. AKUDIKO now recognizes what was meant instead of reading it aloud.
- **Color temperature.** "Licht an, 3000 Kelvin, 100 Prozent" sets exactly 3000 kelvin. Before, a similar white was chosen and confirmed as done.
- **Briefing for somebody else.** "Briefing für Lukas" tells about the day of this person: cancelled lessons, appointments, study time, open tasks, vocabulary and exams. Only those who are informed about the person in the briefing options can hear it.
- **Opening pages.** "Zeige mir das Radio", "Öffne den Kalender" and the same for all other pages work at once, without a further question.
- **Shopping list.** AKUDIKO no longer offers to put something on a list if none is released.
- **"Spielmaschine"** is understood as "Spülmaschine", for example in "Wer hat Spielmaschinendienst?".

## New
- **Similar articles.** If no article in Home Inventory has the wanted name, AKUDIKO names the most similar one, for example "Klarspieler finde ich nicht. Meinst du Klarspüler?". Nothing is booked before a clear "Ja". This needs DODENA Home Inventory 0.1.17.
- **Installed version.** "Welche Version ist installiert?" is answered with the versions of firmware and integration, and the page "Über" opens.
- **Automations and beacons.** The README shows how to find out whether somebody is at home. The state of a person with a beacon is the room, so a comparison with `home` takes this person for absent.

## Upgrade notes
1. Update the integration and restart Home Assistant.
2. Update DODENA Home Inventory to 0.1.17 for misheard and similar articles and for the names of the storage locations.
3. This release only concerns the integration. The current firmware is 0.7.13.
