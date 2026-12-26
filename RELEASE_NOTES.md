# DODENA AKUDIKO — Firmware 0.3.4, Integration 0.3.4

## New
- **"Hey Akudiko" is built in.** Its model is part of the firmware, so the wake word works without files in Home Assistant.
- **"Hey Akudiko" is the default.** The update changes every device once. "Computer" or both can be selected again under "Aktivierungswort" on the device or in Home Assistant.
- A model in `/config/dodena_akudiko/` replaces the built-in one on all devices, for example after training with your own recordings. The sensor "AKUDIKO Aktivierungswort Modell" shows "eingebaut" or the version of your model.

## Upgrade notes
- Update the integration first and restart Home Assistant, then flash the devices.
- To use the built-in model, delete `hey_akudiko.json`, `okay_akudiko.json` and their `.tflite` file from `/config/dodena_akudiko/` and restart the devices.
- If a device responds to other sentences that begin with "Hey", raise "Hey Akudiko Erkennungsschwelle", for example to 65 %.
- Copy your private sounds and the models for "Computer" again if they were replaced.
