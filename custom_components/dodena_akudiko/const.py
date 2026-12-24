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
WEATHER_NAME = "AKUDIKO Wetter"
SCREEN_NAME = "AKUDIKO Bildschirm"
# Options of the pod's select entity, in the order of its pages.
SCREENS = ("Uhr", "Raumklima", "Mikrofontest", "Wecker", "Anker", "Ortung", "Wetter", "Über")
DENIED = "AKUDIKO_DENIED"
MAX_EVENT_AGE = 5
# Deliberately narrow direct-control surface. No arbitrary service, scripts,
# scenes, groups, device/area targets, configuration or administrative APIs.
WRITE_DOMAINS = frozenset({"light", "switch", "climate", "input_boolean", "select", "input_select",
                           "number", "input_number"})
READ_DOMAINS = WRITE_DOMAINS | {"sensor", "binary_sensor"}
BLOCKED_PLATFORMS = frozenset({
    "group", "universal", "homeassistant", "automation", "script",
    "scene", "toggle", "virtual", "helpers",
})
# These helpers act on something else. As with entities without a device, only
# an individual release counts, never the release of a whole domain.
INDIRECT_PLATFORMS = frozenset({"template", "switch_as_x"})
