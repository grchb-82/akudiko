# DODENA AKUDIKO 0.7.16

## Security
- **Misheard authorization codes.** After "Autorisierung erforderlich" every sentence at this device counts as the code, also a misheard one: for up to a minute, and for 30 seconds after a wrong code. No part of a code reaches the voice log or the language model any more. "Abbrechen" ends the waiting.
- **Joined words.** If the speech recognition writes spelling words together, for example "Alphabravo Charlie", the code is recognized as long as there is only one way to read it.
- The language model no longer looks for data a second time when a code is needed. The answer comes several seconds sooner.

## Fixed
- **Times.** AKUDIKO says "17 Uhr 32" instead of "17:32 Uhr", which Piper read as "siebzehn Uhr zweiunddreißig Uhr".
- **Tool words.** Questions such as "Operation add oder list?" are replaced by a question in plain German. If a "Ja" leads to the same question again, AKUDIKO asks for the room or the device instead.
- **Timers.** "Stelle Timer auf 40 Minuten" and "Timer 5 Minuten" start a timer, not a reminder.
- **Tasks of the children** are read in full; only the display shortens them. "Hat Lukas alle Aufgaben erledigt?" is answered with yes or no first.
- **Chatter in the room.** If somebody goes on talking after a complete question or command, only the first sentence counts.
- **Duties.** "Welchen Dienst hat Anna?" names the duty, not the room she is in.
- **Decks.** "Alle Lichter auf der drei aus" means deck 3.
- **Ways by car.** AKUDIKO says that it does not know driving times instead of looking for a train.

## New
- **Questions of the children.** "Wie viele Vokabeln in Englisch 4 offen?", "Bin ich mit Französisch fertig?", "Wie lange brauche ich noch?" or "Wie viele Vokabeln habe ich heute gelernt?" are answered at once, for the child next to the device and only for the named book. "Und in Latein?" continues the question. If it is not clear who is asking, AKUDIKO asks "Für wen?".
- **Doors, windows and motion.** "Ist die Haustür auf?", "Welche Fenster sind offen?", "Wann war die Haustür zuletzt auf?" and "Wann war heute Bewegung im Flur?" use the released sensors. A door contact is never taken for a motion detector.
- **Car.** "Wie voll ist das Auto?", "Wie ist die Reichweite?" and "Hat das Auto einen Fehler?" read the integration of the car, for example Nissan Connect.
- **Official warnings aloud.** New warnings of NINA are read aloud once on every AKUDIKO, during the night mode only severe ones. "Was sind die aktuellen Warnungen?" reads all of them and opens the page.
- **Reminders for others.** "Erinnere Lukas am 6. Januar um 10 Uhr an die Korrektur" reminds another person. If the time or the reason is missing, AKUDIKO asks for it.
- **Numbers as words** work in all fixed sentences, for example "achtzehn Uhr dreißig", "fünfzig Prozent" or "am sechsten Januar".
- **Only "Hey Akudiko"** is answered with "Ja?", and the device goes on listening. "Keinen" ends a question.
- **Misheard sentences.** "Tagesbericht", "Tagesprüfing" and "Tagesbrief hin" start the briefing. "Krufe Anna an", "Macht das Licht an?" and "Die habe ich heute geschlafen?" are understood. For a call the first name is enough if the surname was misheard.

## Upgrade notes
1. For the questions about vocabulary install DODENA phase6 0.1.6 first, then DODENA MATHEMARCH 1.0.2.
2. Update the integration and restart Home Assistant.
3. This release only concerns the integration. The current firmware is 0.7.13.
