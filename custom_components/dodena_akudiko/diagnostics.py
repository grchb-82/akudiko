"""Privacy-preserving runtime diagnostics, excluding beacon identities and positions."""
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict:
    coordinator=entry.runtime_data
    options=coordinator.options
    anchors=coordinator.management.anchors
    pi=options.get("pi_anchor",{})
    pi_available=False
    if pi and "bluetooth" in hass.config.components:
        from homeassistant.components import bluetooth
        pi_available=any(scanner.source==pi.get("source") for scanner in bluetooth.async_current_scanners(hass))
    return {
        "registered_pods":len(options.get("pods",{})),
        "registered_beacons":sum(bool(b.get("consent")) for b in options.get("beacons",{}).values()),
        "shared_areas":len(options.get("shared_areas",[])),
        "private_areas":len(options.get("private_areas",[])),
        "surveyed_anchors":sum(p.get("coordinates") is not None for p in options.get("pods",{}).values()),
        "further_anchors":len(options.get("anchors",{})),
        "pi_anchor_configured":bool(pi),
        "pi_anchor_available":pi_available,
        "pi_anchor_surveyed":pi.get("coordinates") is not None,
        "recent_anchor_samples":[{"rssi_dbm":s.rssi,"average_dbm":s.mean,
                                  "age_seconds":round(anchors.clock()-s.received,1),
                                  "surveyed":s.coordinates is not None}
                                 for s in anchors.fresh()],
    }
