# DODENA AKUDIKO — Integration 0.7.5

## New
- **Sensors by name.** AKUDIKO tells the present value of a sensor directly if the sentence contains its name or an alias: "Aktuelle Ladeleistung der Wallbox" is answered with "Ladeleistung Wallbox: 7,4 Kilowatt."

## Fixed
- **Short questions are understood.** Sentences without a question word, such as "Aktuelle Ladeleistung der Wallbox.", were answered with "NICHT VERSTANDEN".
- **The reason instead of "Dazu habe ich keine Daten."** If a named sensor has no area or is not released, AKUDIKO says so.
- **Devices outside the energy dashboard.** Questions about a car or a wallbox no longer end there; the language model is sent to the released entities.
- **Units as words.** Kilowatts, watt-hours, volts and amperes are spoken in full, and less than one kilowatt in watts.

## Upgrade notes
Update the integration and restart Home Assistant. Firmware 0.7.3 stays installed.

Enter the everyday name of a sensor as an alias in Home Assistant if its own name says little. The sensor needs a released area, and its type has to be released in the options of AKUDIKO.
