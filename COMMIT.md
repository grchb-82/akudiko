# Fix wake word gain lock and anchor status, add central beacons and new display

- Keep the microphone gain usable after loud noise: ignore single peaks, limit automatic reduction to 36 dB and recover to 48 dB in calm periods.
- Extend the wake word audio buffer to 300 ms.
- Write pod texts and buttons that Home Assistant reports as "unknown", so that anchor status, authorization status and beacon alarm routing reach the pods.
- Derive the calibration status from survey and calibration data instead of current reception, and name the missing step.
- Keep existing values, including the calibration, when a beacon registration is edited.
- Register beacons in the integration only, transfer them to all pods and measure up to ten beacons per pod.
- Add a guided beacon calibration at a distance of 1 m.
- Redesign all display views with the angle and double angle frames.
