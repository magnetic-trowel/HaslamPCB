# Antenna sensing board for a public theremin exhibit

The two theremins in our science museum cause more call-outs than any other exhibit on the floor. They drift out of tune by lunch, and every dry winter somebody crosses the carpet, touches the rod and kills an input. I want to keep the cabinets, pitch rods and volume loops and replace the electronics with a board that sends both hand positions over USB to a small computer, which makes the sound.

Rod and loop are about 10 pF each. Each resonates with an off-board air-core coil we wind ourselves, roughly 3 mH for pitch and 7 mH for volume, putting the oscillators somewhere near 700 and 500 kHz. The rod is at the right of the cabinet and the loop at the left, so those connections belong at opposite ends of the board. USB powers it, under 200 mA.

A good result looks like this:

- A hand 60 cm from the rod moves slowly without audible steps. I estimate a millimetre there changes the rod by less than a thousandth of a picofarad, and I'd like a tenth of a millimetre resolved.
- 1000 readings a second for both hands, under 3 ms from movement to USB.
- After ten minutes' warm-up, the board's own drift over a gallery day (18 to 26 °C) looks like no more than 1 cm of hand movement at 60 cm.
- Moving the volume hand doesn't bend the pitch, and the oscillators never pull each other into step.
- A 15 kV static zap to rod or loop does no damage, and the board recovers without a restart.

Anything on the board that touches the antenna node looks like a hand: added capacitance costs range, and if it varies with temperature or humidity it plays a tune. LED drivers, mains wiring and the local AM station reach the rod too. On the old units the pitch even jumped when someone swapped the computer's power supply, since the player's return path runs through our wiring.

Oscillators and measurement method are up to you. It should need no special driver, and should report a broken coil wire as a fault. Two layers if that's good enough.
