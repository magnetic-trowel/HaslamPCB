# Pre-charge, contactor and leakage board for a 400 V classic car

The battery pack is 260 to 420 V, neither side tied to the car body. One board in its box starts, stops and watches it.

**Starting and stopping**

When the 12 V enable wire goes live, charge the inverter's 1000 µF to 95 % of pack voltage within 2 s, then finish closing the two main contactors, one per pole. That puts about 90 J into the resistor (off-board if you like), maybe three times a minute. If the inverter is shorted, give up.

Each contactor coil is 4 ohm. It needs full voltage to pull in, then about 0.5 A to stay in. Losing enable or 12 V must open both, whatever the software does.

**Watching**

- Pack and inverter voltage, to 1 %.
- A welded contactor, found before the next start.
- Leakage resistance, each HV rail to body, refreshed every 30 s. Warn at 500 kohm, fault at 210 kohm, and catch both rails leaking equally. The inverter adds up to 0.5 µF across each. The board mustn't be the leak. While driving, only report a leak; it blocks the next start.

**Connections**

Car 12 V (9 to 16 V, usual car spikes), enable, coils, CAN at 500 kbit/s for status, fused HV wires.

The sealed box gets condensation, -20 to 60 °C. People will plug in a laptop on the CAN side, so treat that barrier as life safety.
