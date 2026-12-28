# Proximity-sensing tile to go under a robot arm's plastic cover

The six collaborative arms on our packing line should slow down when somebody reaches in. The sensing skin we bought for that was hopeless: it saw ghosts on wet mornings, went blind next to the elbow drive, and every time we changed one tile the neighbours needed retuning. I want tiles I can bolt on and forget.

One tile is one circuit board, 200 × 120 mm, and the board itself is the sensor. The front carries about a dozen copper electrodes in a grid and no parts. It sits behind 3 mm of ABS cover. The parts go on the back, 6 mm tall at most, because the earthed aluminium arm casting is only 10 mm behind the board.

I need it to notice an open hand 100 mm from the cover, say which zone it's nearest, and pass that along within 100 ms. The arm covers 25 mm in that time.

Why the old one failed, as far as I can work out:

- **The signal is tiny.** A hand at that distance changes an electrode by some tens of femtofarads at best. The same electrode has a few picofarads to the arm behind it, and tens to any copper on the back of the board. If those count, they win, and the tile flexing looks like a person. The electrodes must see forwards only.
- **Damp and warmth.** Mornings start at 5 °C with condensation, afternoons reach 40 °C. A slow drift must not become a detection. Equally, a hand that stays still must not be quietly learned as background.
- **The drives.** The motor cables run through the arm right behind the tile and switch at 20 kHz with harmonics above.
- **The next tile.** Two tiles sit 5 mm apart edge to edge, and each one's sensing field reaches the other. They must not upset each other, and I won't run an extra wire between them for it.

I had good results on the bench with an FDC1004 capacitance converter, so use that unless you know something better. Its I2C address is fixed, which you'll have to deal with.

Up to 16 tiles hang on one cable run of 6 m total, hopping from tile to tile. It carries 24 V from the arm's tool supply (18 to 30 V, dirty, 0 V bonded to the arm) and RS-485 at 500 kbit/s. Keep each tile under half a watt. In and out connectors go on the back at opposite short ends, low, and locking, because the arm shakes all day. A dead tile shouldn't take the bus down with it. No address switches, please; I'm usually up a ladder.

Any small microcontroller will do. It should send each zone's raw value as well as the decision. An electrode or its shielding that has gone open or shorted must be reported as a fault, never as "nobody there".

Mounting is four M3 screws near the corners, into the arm. That's earthed metal close to your electrodes.

This only makes the arm politer. The certified safety stop is separate and stays as it is.

How you shape the electrodes, how many chips you use and how the tiles take turns is up to you. Four layers is fine. I'd order thirty.
