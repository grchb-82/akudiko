# DODENA AKUDIKO 0.8.0

## New
- **Screens for the DODENA integrations.** KATHARCH, hot water, Home Inventory, ZIGARIA, SOMA and Zyxel each have a screen of their own, as long as the integration is installed and released. KATHARCH can start the cleaning of the room, hot water can take another mode. SOMA and Zyxel open only for the persons who may ask for these values, after the code, and close after 30 seconds. Home Inventory shows numbers, no names.
- **Mode of the hot water.** "Stelle das Warmwasser auf BOOST" or "Warmwasser steht auf GREEN" enters the mode in Hot Water Heat Pump, for the captain and Number One. The integration does not control the heat pump, so AKUDIKO reminds you to change it there. Everybody can ask "Welche Betriebsart hat das Warmwasser?".
- **Confirmation in green.** A request that was carried out is shown for a moment in green, like a refusal in red.
- **Versions.** The page "Über" names firmware and integration. MEHR lists the DODENA integrations with their versions, in red if one is installed but not loaded.
- **Badges as moving anchors.** A device that a person carries and that measures beacons itself can help to locate others. It is an option of every further anchor, counts at most half as much as a fixed one, and only while the fixed anchors locate it precisely enough.

## Changed
- **Private Mode** no longer plays the listening, acknowledge and deny tones. Spoken answers, announcements, alarm clock, warnings and house alerts stay.

## Included from 0.7.19

### Fixed
- **Cleaning.** "Welcher Raum wird gereinigt?", "Welcher Raum wurde als letztes gereinigt?" and "Welcher Raum soll als nächstes gereinigt werden?" are answered at once from the plan of DODENA KATHARCH. If no room is waiting, AKUDIKO names the one that is due next.
- **Markers.** "AKUDIKO_OK" is never read aloud, even in the middle of an answer, and an answer is given only once.
- **Dates.** "bis Mo 18.01.." is spoken as "bis Montag, den achtzehnten Januar".
- **Vocabulary pace.** A book such as "Access 4" is respected. If there is no such book or no value for it, AKUDIKO says so. Several books are told one after the other: "English G Headlight 2: 14 Sekunden."
- **Entries with a meaning.** Whether something is entered already is told only if the device may switch it.

### New
- **Command and code in one sentence.** "Mach im Privatquartier das Licht an, Autorisierung, first name, code". In two steps the command is carried out after the code without repeating it.
- **Switching in private quarters from elsewhere.** With the code everybody can switch light and heating in their own private quarters for five minutes. The captain and Number One can switch everything that is released, also in other private quarters; there every command needs the code again. States, values and calendars of other persons stay closed.
- **Misheard spelling words.** While a code is expected, a similar sounding word is accepted if only one can be meant. First name and code must then match exactly.
- **Locks, gates and the front door.** The captain and Number One can open and close chosen ones with their code, for example "Haustür aufschließen". Every command needs the code, AKUDIKO asks before it opens something, and a message goes to the chosen phones. The language model has no access to them.

## Upgrade notes
1. Update the integration, restart Home Assistant and reload open dashboards once.
2. Install the firmware 0.8.0 on every AKUDIKO.
3. The new screens are hidden at first. Switch them on under MENÜ → Screens, or open them by voice, for example "Zeige mir die Reinigung".
4. A badge needs a firmware of its own that measures beacons. Choose the beacon it carries under "Further anchor". The default limit of 1 m is strict; with few anchors start with 2 to 2.5 m.
5. Locks and gates stay closed to voice until they are chosen in the options under "Locks and gates by code". Choose the recipients of the message there as well.
6. A beacon can be imitated and a code can be overheard. Read the limits in section 8 of the README before choosing the front door, and set the log level of a local speech recognition to "warning", because it may write the spoken code to its log.
