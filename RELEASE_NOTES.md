# DODENA AKUDIKO — Firmware 0.3.2, Integration 0.3.2

## Fixes
- If the model of the second wake word is incomplete, for example because the `.tflite` file has another name than in the manifest, the Home Assistant log now states the reason. Before, the sensor only showed "fehlt".

## New
- **Wake word "Hey Akudiko"** replaces "Okay Akudiko" on the display, in the settings and as file name `hey_akudiko.json`.
- **High-pass filter:** the device removes hum and footsteps below about 90 Hz before it looks for the wake word and before speech recognition.
- **Noise filter:** the setting "Rauschfilter" of each device offers "Aus", "Leicht" and "Mittel" against steady noise such as fans. It runs in Home Assistant and affects speech recognition, not the wake word. The default is "Aus", because many speech recognition services understand unfiltered sound better.
- **Filter test** in the settings of the device: speak five sentences, and the display shows how many of them were understood with each level. A clearly better level can be applied directly. The commands are not carried out and the recordings are not stored.

## Upgrade notes
- Update the integration first and restart Home Assistant, then flash the devices.
- A model named `okay_akudiko.json` stays valid until there is a `hey_akudiko.json`. It responds to the word it was trained with.
- The threshold is now called "Hey Akudiko Erkennungsschwelle" and is taken from the model once more. The old entity "Okay Akudiko Erkennungsschwelle" can be deleted in Home Assistant. Automations that select the wake word have to use the new option names.
- Recordings of "Okay Akudiko" do not fit the new word. Delete them in the AKUDIKO options.
- The filter test sends each sentence to speech recognition three times, which makes 15 requests per run with a cloud service.
- Copy your private sounds and wake word models again if they were replaced.
