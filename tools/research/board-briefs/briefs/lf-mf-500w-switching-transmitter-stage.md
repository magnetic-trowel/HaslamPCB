# 500 W transmitter power stage for 136 kHz and 475 kHz that stays on the air

Five times in the last two winters our club's low-frequency station has lost its power stage, always the transistors and always when the antenna did something. The site is unattended and a 90 minute drive away. I want a replacement that doesn't break and that, when it stops, tells me why.

**The job**

Take a logic-level square wave at the carrier frequency (3.3 or 5 V) and turn it into up to 500 W of clean sine into 50 ohms. Each board serves one band, 135.7-137.8 kHz or 472-479 kHz, but the same bare board, fitted differently, must do for either. Our modes are constant carrier, so no linearity is needed. Transmissions run from two minutes to a solid half hour of key-down.

**Supply**

24 to 48 V DC from surplus supplies, on 2 m of cable. Full power is at 48 V, and I expect roughly a quarter of that at 24 V. At 90 % efficiency that is about 11.6 A in and 55 W of heat, and I don't want worse. The cables get connected live, and one day somebody will connect them backwards. Everything on the board runs from this input, and switching current must not go back up the cable.

**The antenna**

The load is a high-Q resonant circuit hanging in trees. In wind it looks inductive or capacitive by turns; with ice it can go open or short in one cycle. The old stage was happy into a dummy load, then the load went reactive, the transistors switched at the wrong moment, and avalanche killed them. The new one must survive any load, open and short included, arriving at full power. It should shut down within 50 µs of a bad mismatch, retry a few times with a pause, then latch off until transmit-enable is cycled. The antenna feed also collects static and nearby lightning.

Nor may it die if the drive clock stops high or low, or arrives at the wrong frequency.

**Signals**

- Clock in, and a transmit-enable line that is off when disconnected
- Antenna output on a chassis N socket
- Voltages of 0 to 3 V for forward power, reflected power, supply current and heatsink temperature, for our remote monitor
- One logic-level fault output, plus lights showing which trip fired, held until a button on the board is pressed
- 12 V feed for a cooling fan, up to 300 mA

**Output quality**

Every harmonic and spurious product must be at least 43 dB below the carrier, and the filter belongs on this board. The RF output is about 3.2 A, but current and voltage in a tuned output circuit can be several times what the load sees. Our present filter capacitors and coil cores get hot while the heatsink stays cool.

**Mechanics and service**

It goes in a 19-inch case with forced air, on a heatsink along one long edge. Up to 280 x 180 mm. The shed sees -20 to 40 °C and damp. The power transistors must be common types in a big leaded package, replaceable by a volunteer with an iron; we hold spare IRFP4227s, but they aren't compulsory. Hand-wound cores are fine with winding details.

Topology and protection method are yours, but the fast trip must not depend on software. The exciter, antenna tuner and supplies stay as they are.
