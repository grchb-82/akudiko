# DODENA AKUDIKO — Integration 0.7.4

## Fixed
- **Answers are spoken only once.** "Dazu habe ich keine Daten." was spoken twice, or even before the right answer, when AKUDIKO looked a second time in the released entities.
- **A car is not the battery of the house.** Questions such as "Wann ist das Auto vollgeladen?" no longer go to the energy dashboard but to the released entities.
- **Points in time in local time.** The language model received them in UTC, so that an answer could be an hour or two off.

## Upgrade notes
Update the integration and restart Home Assistant. Firmware 0.7.3 stays installed.

For questions about a car, its device needs an area that is released in the options of AKUDIKO, and its sensors have to be released as well.
