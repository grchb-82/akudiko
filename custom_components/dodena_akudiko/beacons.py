"""Transfer format between the central beacon registration and the pods."""
import hashlib
import math
import re
import uuid

MAX_BEACONS = 10
ID_LENGTH = 4
IBEACON, IPHONE = "ibeacon", "iphone"  # values of "kind"; registrations without it use a BLE MAC
MEASUREMENT = re.compile(r"([0-9a-f]{4})=(-?\d{1,3}(?:\.\d)?)\Z")


def ibeacon_payload(config: dict) -> bytes:
    """UUID, major and minor exactly as an iBeacon transmits them (20 bytes)."""
    return (uuid.UUID(config["uuid"]).bytes + config["major"].to_bytes(2, "big")
            + config["minor"].to_bytes(2, "big"))


def ibeacon_key(config: dict) -> int:
    """FNV-1a of the payload. Must match ``ibeacon_key`` in beacon_scan.h."""
    value = 0xCBF29CE484222325
    for byte in ibeacon_payload(config):
        value = ((value ^ byte) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return value


def identity(config: dict) -> str:
    """What the pods recognise this beacon by."""
    if config.get("kind") == IBEACON:
        return f"{config['uuid']}/{config['major']}/{config['minor']}"
    if config.get("kind") == IPHONE:
        return f"{IPHONE}/{config['irk']}"
    return config["address"]


def beacon_ids(beacons: dict) -> dict[str, str]:
    """Map a short, stable transfer ID to every consented beacon label.

    The ID changes with the address or iBeacon identity, so measurements of a replaced beacon can
    never be attributed to its successor.
    """
    result: dict[str, str] = {}
    for label in sorted(beacons):
        config = beacons[label]
        if not config.get("consent"):
            continue
        digest = hashlib.sha256(f"{label}|{identity(config)}".encode()).hexdigest()
        candidates = (digest[i:i + ID_LENGTH] for i in range(0, len(digest), ID_LENGTH))
        transfer_id = next((c for c in candidates if c not in result), None)
        if transfer_id is not None and len(result) < MAX_BEACONS:
            result[transfer_id] = label
    return result


def encode_list(beacons: dict, phones: bool = False) -> str:
    """Complete list for the pod, e.g. ``1a2b=AABBCCDDEEFF;3c4d=I<16 hex digits>;5e6f=P``.

    ``P`` is an iPhone, whose key is transferred separately. Older firmware rejects it.
    """
    def key(config):
        if config.get("kind") == IBEACON:
            return f"I{ibeacon_key(config):016X}"
        if config.get("kind") == IPHONE:
            return "P"
        return config["address"].replace(":", "")
    return ";".join(f"{transfer_id}={key(beacons[label])}"
                    for transfer_id, label in beacon_ids(beacons).items()
                    if phones or beacons[label].get("kind") != IPHONE)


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
