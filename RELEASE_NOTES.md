# Development preview — Desktop 0.1.14 / Integration 0.1.1

- Add shared display-centered LCARS geometry and matching radial touch targets.
- Add a local daily alarm and an optional BLE RSSI diagnostic page.
- Add opt-in domain approvals and explicit entity blocks within classified areas.

## Configuration
Enable automatic domains explicitly in integration options. Configure the daily alarm using the minute-of-day number (390 = 06:30) and alarm switch. BLE diagnostics require the optional anchor package.

## Limitations
The daily alarm uses the current media volume and valid synchronized time; it is not a guaranteed wake-up service. Authorization codes, beacon alarm routing, multiple schedules, snooze, complete LCARS conversion and full anchor diagnostics are pending.
