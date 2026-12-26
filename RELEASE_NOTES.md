# DODENA AKUDIKO — Firmware 0.3.0, Integration 0.3.0

## Fixes
- The weather page can be switched between now, 24 hours and six days again. Swipes and touches were assigned to the wrong page.
- A refused command always shows "ABGELEHNT" with the denial tone. The reason appears below it if it is known, for example "NICHT FREIGEGEBEN".
- A question without data is answered with "Dazu habe ich keine Daten." instead of a refusal.

## New
- **Authorization code:** personal data requires a spoken code in addition to the beacon: first name, three words of the spelling alphabet and three digits. This covers SOMA, Zyxel, your own former whereabouts, your private quarters when asked from outside, and personal calendars. A code is valid for five minutes at the device where it was spoken.
- **History:** ask for past values of released entities, for example "Wie warm war es gestern im Bad?" or "Wann lief die Spülmaschine zuletzt?".
- **Family calendar:** ask for appointments and add new ones by voice. An appointment is added only after a clear "Ja".
- **Calendar page:** appointments of today, and an overview of seven days. Tap a day to open its list.
- **Settings on the device:** change volumes, brightness and threshold by tapping or dragging on the bar.
- **Night mode** ends by daylight: with a light sensor in the room after more than five minutes at 300 lx or more, otherwise at sunrise. The brightness is adjustable.
- **Greeting:** "Guten Morgen, Captain." and "Guten Morgen, Commander." for the captain and the first officer.

## Changed
- Helpers with an area can be read as soon as their device type is released. Changing them still requires an individual release.

## Upgrade notes
- Update the integration first and restart Home Assistant, then flash the devices.
- Set the authorization codes in the AKUDIKO options under "Persons". Until then, SOMA and Zyxel give no answers. The beacon must be assigned to a person in Home Assistant.
- Block helpers that nobody should hear.
- Select the calendars in the options under "Family calendar". Google Calendar requires read and write access to add appointments.
- Everybody in the room hears a spoken code, and a cloud speech recognition receives it. Do not use a code that is valid elsewhere.
- Copy your private sounds and wake word models again if they were replaced.
- Delete the folder `akudiko/` in the root of the repository if it exists. The firmware is in `esphome/akudiko/`.
