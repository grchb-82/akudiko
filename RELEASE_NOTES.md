# DODENA AKUDIKO — Firmware 0.3.5, Integration 0.3.5

## Fixed
- **Lamps behind wall switches and plugs react to commands about light.** Name them under "Entitäten freigeben" → "Schalter, die Licht schalten". AKUDIKO then treats them like lamps in every room, also for "Licht an" and "Licht aus". Releases, blocks and private quarters still apply.
- If a command about light would switch on any other switch, the display now shows the reason NICHT ALS LICHT.
- Home Assistant no longer logs a deprecation warning about `DeviceEntry.config_entries`.

## New
- **Clock for reading from a distance.** Swipe up or down on the clock to choose one of four views: the standard view, a slim frame with larger digits, digits across the full width, or hours above minutes. The digits are up to twice as high. Each device keeps its choice after a restart. All views support Night Mode.
- With several active alarms, tap the alarm time in the large views to see the next one.
- **Listen to the noise filter.** After the "Filtertest", tap AUS, LEICHT or MITTEL to hear a sentence as the speech recognition received it. Another level repeats the same sentence, the same level plays the next one. The recordings stay only in the memory of Home Assistant until you leave the page, for at most 15 minutes.

## Removed
- The stardate on the clock. Its swipe gesture now changes the clock view.

## Upgrade notes
- Update the integration first and restart Home Assistant, then flash the devices.
- Select your light switches once in the options. Never add heaters, or switches that cut the power of smart lamps.
- `akudiko/assets/stardate.h` is no longer used and can be deleted.
- Copy your private sounds and the models for "Computer" again if they were replaced.
