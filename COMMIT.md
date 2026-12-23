# Commit title

Introduce AKUDIKO room profiles and centralized room-aware control

# Commit message

- Migrate the existing desktop pod to the living-room profile and extract a shared ESPHome firmware package.
- Add the DODENA AKUDIKO Home Assistant integration with area classification, pod registration, entity approval and room-source synchronization.
- Route thermostat requests through device-scoped ESPHome events and provide a restricted room-aware LLM API with denial feedback.
- Add opt-in BLE anchor support, beacon identifiers, surveyed coordinates and RSSI calibration for future trilateration.
