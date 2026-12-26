# fix: open the microphone during the readiness tone

- Run microphone and speaker at the same time and open the microphone halfway through the readiness tone
- Show "ICH HÖRE ZU" as soon as the tone ends and "MOMENT" before that
- Report a refusal only if the whole request failed, not after the first wrong tool of the language model
- Distinguish "ABGELEHNT", "NICHT VERSTANDEN" and "SPRACHDIENST GESTÖRT" on the display
- Stay silent if another device already answers the same wake word
- Switch a heater on a plug with "Heizung an" and "Heizung aus" in rooms without a thermostat
- Understand more sentences about the heating without the language model
