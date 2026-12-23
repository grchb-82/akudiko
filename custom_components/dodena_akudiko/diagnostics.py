"""Runtime diagnostics for anchor readiness; no raw identifiers or history."""

from datetime import datetime, timezone

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict:
    coordinator = entry.runtime_data
    options = coordinator.options
    samples = []
    for pod_id, sample in coordinator.anchor_samples.items():
        pod = options.get("pods", {}).get(pod_id)
        if not pod or pod.get("coordinates") != sample["coordinates"]:
            continue
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(sample["received_at"])).total_seconds()
        if 0 <= age <= 60:
            samples.append({"rssi_dbm": sample["rssi_dbm"],
                            "calibrated_rssi_dbm": sample["calibrated_rssi_dbm"],
                            "age_seconds": round(age, 1)})
    return {"registered_pods": len(options.get("pods", {})),
            "shared_areas": len(options.get("shared_areas", [])),
            "private_areas": len(options.get("private_areas", [])),
            "surveyed_anchors": sum(p.get("coordinates") is not None for p in options.get("pods", {}).values()),
            "recent_anchor_samples": samples}
