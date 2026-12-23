# DODENA AKUDIKO Desktop 0.1.13 / Integration 0.1.0

## Device profiles
- Introduce a shared ESPHome firmware package and the first dedicated living-room profile.
- Support migration of the existing test pod to its new network identity using its existing private credentials.
- Keep shared assets in a dedicated AKUDIKO package directory.

## Central room management
- Introduce a configurable Home Assistant integration with shared areas, private quarters, registered pods and explicit approval of individual entities.
- Provide temperature sensor and thermostat assignment via the central configuration and a dedicated synchronization action.
- Route touchscreen thermostat adjustments through native device-scoped events.

## Permission-aware voice control
- Provide a dedicated AKUDIKO LLM API for reading approved devices, switching individual lights and switches, and adjusting thermostats.
- Deny access to other private quarters, unknown origins, unclassified areas and unsupported targets.
- Use the existing denial tone for rejected requests.
- Require the AKUDIKO API to be the exclusive control route in the pods' conversation configuration.

## Trilateration foundations
- Add optional local X/Y/Z anchor coordinates and per-anchor RSSI calibration.
- Prepare an opt-in passive BLE sampling package for an explicitly selected beacon.
- Associate recent readings with an anchor and a beacon identifier for future position estimation.

## Installation
See the README for the living-room OTA migration, private asset requirements, integration setup and exclusive voice API configuration.
