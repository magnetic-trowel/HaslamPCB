# Six matched one-pulse-per-second outputs from a 10 MHz reference

This small box turns whichever 10 MHz standard is on my bench into six identical PPS signals for counters and receivers.

Input is a BNC: sine from 0 to +13 dBm into 50 ohms, or 3.3 V logic. A second BNC takes a 3.3 or 5 V pulse; after I press a button, the next pulse sets the second to within one 10 MHz cycle. After that the outputs follow the 10 MHz alone.

Each output is a BNC driving its own 50 ohm cable and load, at 1.5 to 2.5 V into that load, with a pulse around 20 µs wide. Users trigger at 1 V, so what counts is the rising edge there:

- 10-90 % rise under 1.5 ns
- under 200 ps spread between the six connectors
- under 10 ps rms jitter against a +10 dBm input

Unused outputs will be left open, and that must not disturb the others.

The divider itself can be humble, even a tiny microcontroller, provided its own timing never reaches an output. The danger is at the far end. Six loads switch in the same nanosecond, a step of up to 300 mA, just as the edge everyone measures is being made.

Power is 5 V from a USB-C charger, noisy. One LED shows that 10 MHz is present. No display, no network, ideally near thirty parts.
