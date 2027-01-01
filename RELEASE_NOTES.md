# DODENA AKUDIKO 0.7.15

## Fixed
- **Heating presets.** "Schlafmodus" and "Nachtmodus" are understood as the preset "Schlaf". Before, the language model could choose "Abwesend" instead, and this was confirmed. Now only a preset that was named is set; if the thermostat does not offer it, AKUDIKO says so.
- **More sentences for the heating.** "Heizung an, Schlafmodus", "Voreinstellung Schlaf" and "Thermostat, Modus Schlaf" work at once, without the language model.
- **Radio with a volume.** "Radio an, 15 Prozent" starts the radio and sets its volume, also with a number in words. Before, the previous station could start at the old volume.
- **Questions.** A question is no longer answered with the confirmation tone alone. If there is no answer, AKUDIKO says so.
- **Daily briefing.** The misheard "Tag is briefing" starts the briefing as well.

## New
- **Temperature.** "Welche Temperatur?" and "Wie warm ist es in der Küche?" are answered at once, with the sensor set at the device, the thermostat or the only temperature sensor of the room.
- **Can it be reached?** "Ist die Stehlampe erreichbar?" and "Welche Geräte sind nicht erreichbar?" are answered for all released devices, also for a kind of device or a room.
- **Misheard names.** If the name of a device was misheard, AKUDIKO takes the released one that sounds most alike. A smaller resemblance is enough in the own room and for names that exist once in the house. Questions are answered with the right name; before switching, AKUDIKO asks "Meinst du …?" and waits for a "Ja".

## Upgrade notes
1. Update the integration and restart Home Assistant.
2. This release only concerns the integration. The current firmware is 0.7.13.
