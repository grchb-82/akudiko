# DODENA AKUDIKO — Firmware 0.2.2, Integration 0.2.2

## Fixes
- Thermostats are no longer refused because of an uneven setpoint such as 20.3 °C, a frost protection value below 5 °C or the heat/cool mode with a single setpoint.
- If a thermostat cannot be changed, AKUDIKO says why and the display shows the reason, for example "NICHT FREIGEGEBEN" or "BEREICH FEHLT".
- Thermostats that belong to another device take the area of that main device.
- The display waits up to ten seconds for slow battery-powered thermostats.
- Without a room, a request applies to the room of the AKUDIKO that was asked. The integration enforces this for the language model as well, so "Thermostat auf Eco" no longer reaches the dishwasher or the heating of another room.
- Appliances that exist only once in the house, such as the dishwasher, still work without naming a room. If a device exists several times but not in this room, AKUDIKO asks for the room.

## New
- Room climate: MODUS opens the presets of the thermostat.
- Voice: "Thermostat auf Eco", "Heizung auf 21 Grad", "Thermostat aus" and "Heizung im Büro auf 20 Grad" are carried out locally.
- Weather: swipe up or down for a scan of the next 24 hours and for six days. Tap an hour in the scan to see its symbol, temperature and rain.
- MATHEMARCH: swipe up or down for the learning plan of a child with minutes, subject and activity of the open tasks. Overdue tasks are red, homework is marked "HA".
- The firmware uses the image format required by ESPHome 2027.1.0.

## Upgrade notes
- Update the integration first and restart Home Assistant, then flash all devices.
- Copy your private sounds and wake word models again if the package replaced them.
- The room rule needs "AKUDIKO" as the conversation agent of the voice assistant.
- The learning plan shows the titles of all open tasks in the to-do list selected for the child in MATHEMARCH. Everybody in the room can read them.
- Delete the folder `akudiko/` in the root of the repository if it exists. The firmware is in `esphome/akudiko/`.
