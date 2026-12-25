# DODENA AKUDIKO — Firmware 0.1.27, Integration 0.1.12

## Fixes
- The display light "Displayhelligkeit" is now a configuration entity and no longer switches off with all lights of a room or floor.

## Voice calls
- "Rufe Lukas an" calls the pod next to that person, "Rufe im Büro an" the pod of a room.
- The called pod rings. Accept or decline on the display.
- Hold the talk button to speak. Nothing is transmitted before the call is accepted or while the button is released.
- Speech goes directly from pod to pod, encrypted with a new key for every call.
- New settings: "Anrufton Lautstaerke" and the substitution `call_sound`.

## Upgrade notes
- Update the integration and flash all pods.
- Keep the ESPHome API encryption enabled.
- Pods need to reach each other on UDP port 6060.
