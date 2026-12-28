# DODENA AKUDIKO — Integration 0.7.1, Firmware 0.7.1

## Fixed
- **Starting the battle.** Misheard sentences such as "Ziel der Fassung" and short sentences with "Gefechtsstation" start it as well.
- **Asking for appointments.** "Wann ist Lukas nächster Zahnarzttermin?" finds "Zahnarzt Lukas" and also looks at the place of an appointment. If there is none, AKUDIKO says so: "Ich finde keinen Zahnarzttermin für Lukas."

## New in the battle
- **3D ships.** Every opponent turns in a globe of lines. Fighters are small, cruisers are large. Most ships are generated, some peoples have designs of their own.
- **Shields.** Hits drain the shields first. The key SCHILDE shows their energy, an arc around the globe shows those of the opponent, and AKUDIKO announces "Schilde bei 73 Prozent." At 0 % they fail and recharge slowly.
- **Lock on the target.** The display shows its quality. Nebulae, storms, cloaking and jamming make it worse, "Ziel scannen!" improves it. From the third mission on, search the frequency by swiping up or down, or say "Frequenz modulieren!". "Schildfrequenz ändern!" weakens the next hits.
- **Agile ships** dodge most torpedoes; phasers are the better choice.
- **Free orders.** "Funkspruch: Ergebt euch!" or "Energie von den Schilden auf die Waffen!" – the language model interprets the order, AKUDIKO limits its effect.
- **Peoples.** Some are well known, others are invented by the language model together with their ships. AKUDIKO remembers them and how the last encounter ended.
- **Plans you can see.** Wings move forwards before an attack and fold back before a retreat. A damaged ship has a hanging wing.
- **The Borg** adapt to every weapon. Holding out for eight turns counts as a success.
- **Weapons.** Our phasers glow orange and our torpedoes red; every people has its own color.

## Upgrade notes
1. Update the integration and restart Home Assistant.
2. Install firmware 0.7.1 on every AKUDIKO. The battle starts only after both are updated.
