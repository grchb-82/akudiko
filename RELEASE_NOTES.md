# DODENA AKUDIKO 0.7.7

## Fixed
- **DB Info works at home.** The tracker of a beacon now reports the coordinates of the home zone. Before, a person at home had no coordinates, and connections that start at this person failed.
- **The location card keeps the last place.** If a beacon is not heard, its last place stays on the card, faded and dashed. After 15 minutes the card adds "Zuletzt", and it says "Unterwegs" when the person is away.
- **"NICHT VERSTANDEN" only when it is true.** If AKUDIKO understood a question but has no data for it, it now says so.
- **iPhones at ANGIRA and ZIGARIA.** Until now only AKUDIKOs and the Raspberry Pi could measure paired iPhones. Anchors with DODENA ANGIRA 0.2.0 or DODENA ZIGARIA 0.3.0 and newer now measure them as well. They get the keys by themselves, encrypted so that only the respective anchor can read them.
- **No outdated location after a restart.** When Home Assistant restarts or a device reconnects, the device repeats its last measurement. AKUDIKO took it for a new one, so a beacon could appear in a room it had left long ago.
- **Correct after 25 days without a restart.** From then on, an AKUDIKO searched for beacons every 10 instead of every 30 seconds, and an old "ABGELEHNT" or an old notice of the room climate could come back.

## New
- **Bus and train by voice.** "Wann fährt der nächste Bus nach …?", "Und der danach?" and "Wann muss Anna zur Schule los?" are answered with the connections set up in [DB Info](https://github.com/EiS94/db_info), including delays, cancellations and the time to leave.
- **Any other destination.** Optionally AKUDIKO also searches connections that are not in DB Info, with or without a start. The timetable comes from [Transitous](https://transitous.org), a free service for non-commercial use ([sources](https://transitous.org/sources/)). Start, destination and time are sent there, never where a person is. This is off by default.
- **Rooms and anchors as lists.** The options have the new entries "Räume als Liste" and "Anker als Liste". Administrators can also take over a finished list with the action `dodena_akudiko.set_plan`.
- **ZIGARIA.** The detergent scale DODENA SCALOS is now called DODENA ZIGARIA. AKUDIKO finds its stock under the new and the previous names.

## Upgrade notes
1. Update the integration and restart Home Assistant.
2. Reload dashboards in the browser once.
3. Install the firmware on every AKUDIKO.
4. Install DODENA ANGIRA 0.2.0 or DODENA ZIGARIA 0.3.0 on the anchors that shall measure iPhones.
5. To search any destination, switch it on in the options of AKUDIKO under "Bus und Bahn".
