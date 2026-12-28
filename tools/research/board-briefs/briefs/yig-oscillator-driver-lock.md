# Driver and phase lock for a surplus 2-8 GHz YIG oscillator

YIG oscillators from scrapped analysers are wonderfully quiet, but each is a metal cube with coils, a heater and awkward supplies. I want one board that turns a cube into a bench source, run from a 24 V, 2 A brick and set over USB.

What the cube needs:

| Load | Requirement |
|---|---|
| Main coil | 100-400 mA for 2-8 GHz (20 MHz/mA), 10 ohm, up to 50 mH |
| FM coil | up to 30 mA either polarity, about 1 ohm and 2 uH, 310 kHz/mA |
| Oscillator | +15 V at 150 mA, -5 V at 50 mA |
| Heater | 24 V, 100 mA warm, 250 mA cold |

The -5 V is gate bias: if +15 V is ever present without it, at power-up, power-down or in a fault, the oscillator dies. Pulling the 24 V plug at full coil current must be harmless too.

Current noise is frequency noise: one nanoamp in the main coil is 20 Hz. Unlocked, the driver's share of the drift should stay within 200 kHz over ten minutes once warm, at constant room temperature. That is only 10 uA in 400 mA, while whatever regulates the current burns watts on the same board.

For the lock, an external coupler gives me about -5 dBm of the output on SMA, and a clean 100 MHz reference comes in on a second SMA at about +5 dBm. Only the FM coil is fast enough to correct with, and its range is small, so a warming cube must not push it to the end stop during a long session. At 8 GHz I'm hoping for -95 dBc/Hz at 10 kHz offset, with no spurs from your converters above -70 dBc. Outside the loop bandwidth I want to see the oscillator's own noise, not the driver's. Steps of 1 MHz are plenty. Add a lock light.

The cube bolts to my heatsink and connects through 30 cm of twisted wires to a pluggable connector. The board mounts beside it and can share the heatsink along one edge. SMAs belong on the edge opposite the coil wiring.

Loop bandwidth, converter resolution and supply scheme are yours. No sweeping or levelling needed.
