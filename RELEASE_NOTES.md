# DODENA AKUDIKO — Firmware 0.3.3, Integration 0.3.3

## Fixes
- The filter test no longer stops with "NICHT GESENDET". The encryption needed more internal memory for a recording than the device has.
- The same problem affected the training page ("NICHT GESPEICHERT") and the transfer of the model for "Hey Akudiko" to the devices.
- If a transfer fails, the ESPHome log and the Home Assistant log now state the reason.

## Upgrade notes
- Update the integration first and restart Home Assistant, then flash the devices.
- Copy your private sounds and wake word models again if they were replaced.
