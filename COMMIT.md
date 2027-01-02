# fix: relative volume, authorization code, pronunciation, false confirmations

- Recognize "Autorisieren" like "Autorisierung", and never pass a sentence that begins with it to the language model or the voice log
- Accept spelling words that the speech recognition has joined or divided wrongly, and ignore "Stopp" after the code
- Raise and lower the volume by the percentage that was said instead of setting it
- Never confirm a request for which the language model carried out nothing
- Understand more sentences for starting the radio and for its volume
- Ask what a reminder is about if only the time was said
- Wait with the greeting until the speech output is available
- Speak "2. Januar" as "zweiter Januar" in the right form
- Add a list for the pronunciation of words and names, with "Captain" and some school books
- Show the integration as "AKUDIKO" in HACS and Home Assistant
