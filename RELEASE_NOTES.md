# DODENA AKUDIKO — Firmware 0.5.0, Integration 0.5.0

## New
- **A second design.** "Reduktion" does without the LCARS frame: grey tones, a strict grid and one signal color that marks what applies right now. It comes in a light and a dark version. Choose it under "Über" → MENÜ → DESIGN or with the entity "AKUDIKO Design", separately for each device.
- **Two clocks for the new design.** Swipe up or down to change between hands and large digits.
- **Your doorbell shows who is there.** An AKUDIKO learns the sound of your doorbell: open KLINGEL ANLERNEN in the settings, press START and ring three times. From then on all devices show the picture of a camera from Home Assistant as soon as one of them hears the bell.
- **Adjustable to your camera.** Choose camera, duration, section and magnification in the options under "Haustürklingel". BILD on the device shows the section as a test.
- **Private by design.** Recognition runs on the device and nothing is recorded. Pictures are transferred encrypted and not stored.
- **Ready for automations.** The event "AKUDIKO Klingel" can start your own automations, for example a message to your phone.

## Fixed
- If a transfer to a device could not start, for example due to a lack of memory, the keys of registered iPhones are now sent again.

## Upgrade notes
- Update the integration, restart Home Assistant and flash all devices. LCARS stays selected until you choose another design.
- ESPHome downloads the typeface Inter while compiling.
- The doorbell is only recognized while the microphone is running, which means that the wake word has to be switched on. It is not recognized in private mode.
