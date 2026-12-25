# DODENA AKUDIKO — Firmware 0.2.1, Integration 0.2.1

## Fixes
- Wake word: the automatic microphone gain stops at 54 dB. Above that, nearby speech was distorted and "Computer" was recognised less reliably. The repository contained an outdated `mic_level.h`.
- Entities of SOMA and Zyxel that were released one by one could be asked by everybody. SOMA now answers only the captain, Zyxel only the captain and Number One.

## New
- AKUDIKO finds the installed DODENA integrations and answers questions about them:
  - KATHARCH: "Wann wurde das Bad gewischt?"
  - Home Inventory: "Wie viel Waschpulver ist noch da?"
  - SCALOS: "Wie viel Weichspüler ist noch da?"
  - MATHEMARCH: "Was muss Lukas heute lernen?", without grades
  - phase6: "Wie viele Vokabeln sind fällig?"
  - Hot Water Heat Pump: "Ist noch genug warmes Wasser da?"
  - Zyxel: "Gibt es neue Geräte im WLAN?"
  - SOMA: "Wie habe ich geschlafen?"
- These sentences are answered locally. Other wordings are answered by the language model, which receives the values it needs.
- KATHARCH: "Reinige die Küche", "Sauge das Bad" or "Reinige alle Räume" starts a cleaning. Private quarters can only be cleaned from inside or with an authorization.
- Home Inventory: take articles from the stock or add them, for example "Ich habe eine Packung Waschpulver verbraucht". AKUDIKO asks first and books only after a clear "Ja" within one minute.
- Health and network values stay out of the talks of other persons and out of the voice log.
- New option "DODENA-Integrationen" to deselect single integrations.

## Upgrade notes
- Select the beacon of the captain in the AKUDIKO options. Until then SOMA and Zyxel do not answer.
- Questions about the household stock need Home Inventory 0.1.16 or newer.
- Update the integration, restart Home Assistant and flash all devices for the wake word fix.
- Delete the folder `akudiko/` in the root of the repository if it exists. The firmware is in `esphome/akudiko/`.
- Copy your private sounds and wake word models again if the package replaced them.
