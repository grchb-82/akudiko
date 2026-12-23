"""Transfer format between the central beacon registration and the pods."""
import hashlib
import math
import re

MAX_BEACONS = 10
ID_LENGTH = 4
MEASUREMENT = re.compile(r"([0-9a-f]{4})=(-?\d{1,3}(?:\.\d)?)\Z")


def beacon_ids(beacons: dict) -> dict[str, str]:
    """Map a short, stable transfer ID to every consented beacon label.

    The ID changes with the address, so measurements of a replaced beacon can
    never be attributed to its successor.
    """
    result: dict[str, str] = {}
    for label in sorted(beacons):
        config = beacons[label]
        if not config.get("consent"):
            continue
        digest = hashlib.sha256(f"{label}|{config['address']}".encode()).hexdigest()
        candidates = (digest[i:i + ID_LENGTH] for i in range(0, len(digest), ID_LENGTH))
        transfer_id = next((c for c in candidates if c not in result), None)
        if transfer_id is not None and len(result) < MAX_BEACONS:
            result[transfer_id] = label
    return result


def encode_list(beacons: dict) -> str:
    """Complete list for the pod, e.g. ``1a2b=AABBCCDDEEFF;...``."""
    return ";".join(f"{transfer_id}={beacons[label]['address'].replace(':', '')}"
                    for transfer_id, label in beacon_ids(beacons).items())


def decode_measurements(value: str, beacons: dict) -> dict[str, float]:
    """Read ``sequence|id=rssi;...`` and return RSSI by registered label."""
    _, separator, entries = value.partition("|")
    if not separator:
        return {}
    labels = beacon_ids(beacons)
    result = {}
    for entry in entries.split(";"):
        match = MEASUREMENT.fullmatch(entry)
        if not match or match[1] not in labels:
            continue
        rssi = float(match[2])
        if math.isfinite(rssi) and -127 <= rssi <= 0:
            result[labels[match[1]]] = rssi
    return result
