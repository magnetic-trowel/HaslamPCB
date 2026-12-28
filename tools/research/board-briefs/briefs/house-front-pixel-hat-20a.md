# Four-output pixel HAT for lights on the front of a house

Every December I put addressable LED strips along the gutters and windows, run by a Raspberry Pi 4 in a plastic box in the porch. I want one board on top of the Pi to replace the breadboard and inline fuses.

**Outputs**

- Four of them, each a pluggable screw terminal with plus, data and ground.
- Up to 5 A each, 300 pixels each. The software limits brightness to stay inside that.
- Strips are WS2812B type (5 V) one year and WS2815 type (12 V) another, never mixed. Both want 5 V data at 800 kbit/s.
- Up to 10 m of ordinary three-core cable before the first pixel.

**Power in**

- One supply, 5 V or 12 V, up to 20 A in total including whatever the Pi takes, on terminals that really take that current and the thick wire that goes with it.
- With 12 V, the board also powers the Pi: 5.1 V, 3 A, through the header.
- With 5 V, I'm happy to run the Pi from its own USB-C plug. If you can feed it safely from the same supply, even better.
- No jumper that puts 12 V on the Pi when I get it wrong in the dark. Wrong polarity on the input shouldn't kill anything either.
- Somebody will plug in USB-C while the board is powered. That must be harmless.

**Data**

- All four outputs refresh together, 30 times a second, without glitches when Linux is busy. The Pi 4 doesn't have four matching hardware outputs for this in the usual library, so choose how to do it. A small helper microcontroller is fine.
- At 5 A, the ground wire of a 10 m cable drops about a third of a volt, so the first pixel doesn't share the board's idea of zero. Add the ringing of a long unterminated wire, and that's where my random flashes come from.
- If the Pi is running and the strip supply is off, the data lines mustn't try to power the strips.

**When a strip shorts**

It happens every year, usually water in a connector. That output must switch off and the other three and the Pi must carry on. Plain fuses don't manage it: the supply collapses before the fuse blows and the Pi reboots. On the other hand, my strips have 1000 µF across their far ends, and plugging one in must not look like a short. I'd like the Pi to know which output has tripped and be able to turn it back on, plus a red LED beside each terminal.

**Fit**

It follows the Raspberry Pi HAT+ rules, including the ID EEPROM. The board may be bigger than the Pi if the terminals need it, but USB, Ethernet and the SD card stay reachable, and there must be room below for a small stick-on heatsink. All field wiring along one edge, please.

The box is closed, with no fan, between -10 and 35 °C outside. The Pi already makes about 5 W in there, so I'd like the board to add no more than about 6 W at full load. The 3.3 V logic and 20 A share this board, and I don't want one to hear the other.

Two layers if the copper is enough, heavier copper is fine.
