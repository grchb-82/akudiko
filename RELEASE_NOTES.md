# DODENA AKUDIKO 0.8.1

## Fixed
- **Authorization code.** "Autorisieren" announces a code like "Autorisierung" does. A sentence that begins with one of these words never reaches the language model or the voice log of AKUDIKO, even if the code was not understood.
- **Misheard codes.** Spelling words that the speech recognition has joined or divided wrongly are put right if only one meaning is possible. "Stopp", "Danke" and "Bitte" after the code do no harm. The code itself must still be exactly right.
- **Volume.** "Um 20 Prozent lauter" raises the volume by 20 percentage points instead of setting it to 20 percent. This applies to the voice, the radio and other players.
- **Confirmations.** "Erledigt" is no longer said if nothing was carried out.
- **Radio.** "Ich spiele Radio", "Spieleradio", "Spiele lauter" and "Lauter, lauter" are understood without the language model.
- **Reminders.** "Erinnere mich in 20 Minuten" asks what the reminder is about. "Egal" leaves it open.
- **Greeting.** After a restart the greeting waits until the speech output of Home Assistant is available.
- **Dates.** "der 2. Januar" is spoken as "der zweite Januar".

## New
- **Pronunciation.** A list in the options of the speech assistant says how words and names are spoken, for example "Captain = Käpten". Some entries are given, and your own can be added. Displays keep the original spelling.

## Changed
- The integration is called "AKUDIKO" in HACS and Home Assistant.

## Upgrade notes
1. Update the integration and restart Home Assistant.
2. The firmware 0.8.0 belongs to this version.
3. Check the list "Pronunciation" under "Voice assistant and language model" in the options.
4. A local speech recognition such as Whisper writes every sentence to its own log, also a spoken code. Remove such lines before you share the log.
