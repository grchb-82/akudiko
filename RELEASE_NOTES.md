# DODENA AKUDIKO — Firmware 0.4.0, Integration 0.4.0

## New
- **Your iPhone is your beacon.** On any AKUDIKO, open "Über" → MENÜ, go to IPHONE ANLERNEN and press ÄNDERN, choose the person and press START. On the iPhone, open Settings → Bluetooth, tap the name shown on the display and confirm the pairing. No app is needed.
- **Register once, recognized everywhere.** One AKUDIKO is enough. Home Assistant passes the key on to all others, and to the Raspberry Pi anchor.
- **Protected registration.** If a person has an authorization code, it has to be spoken at the device first. Only then does the iPhone take over the rank of captain or Number One. Home Assistant shows a notification for every new iPhone.
- **Private by design.** The key of the iPhone is transferred encrypted and appears neither on the display nor in logs, entities or diagnostics. Withdrawing the consent deletes it from Home Assistant and all devices.
- **Key entry by hand.** The beacon dialog accepts an existing identity key (IRK) in hexadecimal or Base64 notation.

## Upgrade notes
- Update the integration, restart Home Assistant and flash all devices. Devices with older firmware do not recognize iPhones.
- If the captain or Number One registers an iPhone without an authorization code, add the new beacon under "Captain und Nummer 1" in the options.
- Other ESPHome devices used as anchors do not measure iPhones.
