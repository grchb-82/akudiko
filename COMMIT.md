# fix: answer questions about a sensor by its name or alias

- Speak numbers and points in time of a sensor directly, for example "Aktuelle Ladeleistung der Wallbox"
- Say why a named sensor cannot be read instead of "Dazu habe ich keine Daten."
- Send the language model to the released entities if a device is not in the energy dashboard
- Treat sentences such as "Aktuelle ..." as questions
- Speak kilowatts, watt-hours, volts and amperes as words
