# fix: transfer of recordings and wake word models

- Encrypt and decrypt transfers in small pieces, because the internal memory of the device is too small for a whole recording or model
- Limit the length of the recordings of the filter test
- Log why a transfer has failed on the device and in Home Assistant
