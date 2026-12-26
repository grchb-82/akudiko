# feat: high-pass filter, selectable noise filter and wake word "Hey Akudiko"

- Report a missing or unusable model file of the wake word in the log instead of only showing "fehlt"
- Rename the second wake word to "Hey Akudiko" and its manifest to `hey_akudiko.json`
- Remove hum and footsteps with a high-pass filter before wake word detection and speech recognition
- Add the setting "Rauschfilter" with the levels off, light and medium for each device
- Add the page "Filtertest", which compares the levels with five spoken sentences and suggests the best one
