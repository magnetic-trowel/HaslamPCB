# Slide, pan and tilt controller on a camcorder battery

We sell a small camera slider with a pan and tilt head, and it needs one controller board for all three motors. Interview filmers clip on a 7.2 V camcorder battery, set two end positions from a phone over Bluetooth, and press go. A move lasts 3 to 30 minutes, all three axes start and finish together, and nobody a metre away should hear it.

The motors are two-phase steppers, 0.6 A and 4 ohms per phase, on leads up to 1 m. A pack runs from 8.4 V full to 6.0 V empty, and the move must look the same at both ends. Two hours of moves from a small 2.2 Ah pack would please us.

**Tilt is the worry.** The camera is front-heavy and only motor current holds it up. If someone pulls the battery, tilt must hold for another 5 seconds while the board beeps, so a hand can get there. Slide and pan can let go. An emptying battery needs more notice: warn the phone, ease the move to a stop, and keep enough back to hold tilt for ten minutes.

Batteries get swapped live, with a scrape at the contacts. That must not damage anything or twitch the head.

The board fits an 80 x 50 mm pocket, 15 mm deep, inside an aluminium carriage with a plastic lid. Use a certified Bluetooth module.
