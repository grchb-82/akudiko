# DODENA AKUDIKO 0.7.6

## Fixed
- **No more constant "ES KLINGELT".** Three similar everyday sounds were enough to be learned as the doorbell, and AKUDIKO then heard it all the time. Learning now takes five rings, and a sound is only accepted if nothing else heard meanwhile resembles it.
- **The view of the doorbell closes.** A sound that goes on counts only once. After a touch, the AKUDIKO shows no further ringing for one minute.
- **A clear reason instead of "KEIN BILD".** If no camera is chosen in the options, the display says "KEINE KAMERA GEWÄHLT".

## New
- **Pause after too many rings.** If the sound is recognised more than four times in ten minutes, AKUDIKO ignores it for half an hour, and the page for learning shows "PAUSIERT".

## Upgrade notes
1. Update the integration and restart Home Assistant.
2. Install the firmware on every AKUDIKO.
3. Learn the sound of the doorbell again; the sound learned before is no longer used.
4. Choose the camera in the options of AKUDIKO under "Haustürklingel" if the display asks for it.
