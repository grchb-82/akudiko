"""Shared protocol and configuration constants."""

DOMAIN = "dodena_akudiko"
API_ID = DOMAIN
NAME = "DODENA AKUDIKO – Raumsteuerung"
PROFILE_NAME = "AKUDIKO Profil"
REQUEST_NAME = "AKUDIKO Temperaturanforderung"
DENIAL_NAME = "AKUDIKO Sprachsteuerung abgelehnt"
SENSOR_CONFIG_NAME = "Raum Temperaturfuehler Entity-ID"
THERMOSTAT_CONFIG_NAME = "Raum Thermostat Entity-ID"
APPLY_NAME = "Raumzuordnung uebernehmen"
MEASUREMENT_NAME = "AKUDIKO Anker Messwerte"
BEACON_LIST_NAME = "AKUDIKO Beacon Liste"
LOCATION_VIEW_NAME = "AKUDIKO Ortung Ansicht"
LOCATION_PLAN_NAME = "AKUDIKO Ortung Plan"
LOCATION_POSITION_NAME = "AKUDIKO Ortung Position"
FAST_SCAN_NAME = "AKUDIKO Schnellmessung"
DENIED = "AKUDIKO_DENIED"
MAX_EVENT_AGE = 5
# Deliberately narrow direct-control surface. No arbitrary service, scripts,
# scenes, groups, device/area targets, configuration or administrative APIs.
READ_DOMAINS = frozenset({"light", "switch", "climate", "sensor", "binary_sensor"})
WRITE_DOMAINS = frozenset({"light", "switch", "climate"})
BLOCKED_PLATFORMS = frozenset({
    "group", "template", "universal", "homeassistant", "automation", "script",
    "scene", "switch_as_x", "toggle", "input_boolean", "virtual", "helpers",
})
