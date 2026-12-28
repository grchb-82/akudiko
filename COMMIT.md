# feat: energy dashboard by voice, firmware from GitHub, and updates in Home Assistant

- Answer questions about a helper by its name or alias, for example "Wer hat Mülldienst?"
- Treat singular and plural in the names of helpers as the same word
- Send only fitting questions to the calendar and to KATHARCH
- Let the language model look into the released entities before AKUDIKO says that there is no data
- Do not greet back when the wake word was misheard as a greeting
- Read consumption, costs, yields, the largest consumers and the present power from the energy dashboard
- Load the firmware from GitHub through the device profile
- Add an update entity for every AKUDIKO that installs a new firmware with ESPHome on request
