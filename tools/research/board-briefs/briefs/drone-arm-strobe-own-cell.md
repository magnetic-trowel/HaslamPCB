# Self-powered anti-collision strobe for drone arms

**Need:** clip-on strobe for survey drones at twilight and night. US rules want lighting visible for 3 statute miles. No wiring into the aircraft. Four per drone, one at each arm end, facing outward.

**Light:** white, 60 flashes a minute. At least 25 cd effective (Blondel-Rey) everywhere within 60° left or right of straight out and 15° up or down. Flash length is open, 100 ms maximum. Estimate for bare LEDs at 50 ms: 800 lm, 6 W during the flash, 0.3 W average. The same board also gets built with red or green LEDs; those may be dimmer.

**Power:** one 600 mAh LiPo pouch on a two-wire plug, 40 x 30 x 5 mm, rated 1C continuous discharge. On our prototype the cell sagged and the controller reset on every flash once it was cold. USB-C charging.

**Runtime:** 3 h at 0 °C on a cell that has lost a fifth of its capacity. Last flash within 10 % of the first.

**Mechanical:** board no bigger than the cell it is taped to, under 8 g assembled. LEDs on the outward face. Constant motor vibration. No heatsink.

**Controls:** one button that can't be knocked off in flight, plus charge and low-cell indication.

**Must not happen:** LEDs stuck on. Six watts continuous will cook the board and the cell behind it.

Not needed: radio, sync between units.
