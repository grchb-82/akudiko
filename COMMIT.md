# feat: answer children, doors, car and warnings without the language model, protect misheard codes

- Security: count every sentence after "Autorisierung erforderlich" as the code, so that no part of a misheard one reaches the log or the language model
- Security: recognize spelling words that were written together
- Fix: say times as "17 Uhr 32", which every voice reads correctly
- Fix: never read words of the tools aloud, and end a question that leads nowhere
- Fix: start a timer with "Stelle Timer auf 40 Minuten" instead of a reminder
- Fix: read the tasks of the children in full, and answer yes-or-no questions with yes or no
- Fix: ignore chatter in the room after a complete question or command
- Fix: answer "Welchen Dienst hat Anna?" with the duty, understand "auf der drei" as deck 3, and do not look for trains when somebody asks for the way by car
- Answer questions of the children about their vocabulary by subject and book, with MATHEMARCH 1.0.2 and phase6 0.1.6
- Answer questions about doors, windows, motion and the car
- Understand numbers as words in all fixed sentences
- Remind other persons, also on a date, and ask for what is missing
- Read official warnings aloud on request, and new ones once by themselves
- Understand more misheard sentences for the briefing, calls, light and sleep
