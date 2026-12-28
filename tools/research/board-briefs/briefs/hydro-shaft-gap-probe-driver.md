# Shaft gap probe driver for a volunteer-run hydro station

Probes watch the shaft of our 1950s hydro turbine move in its bearing. One driver box has died and a replacement costs too much. I want one that our volunteers can build and understand.

The probe stays: a standard 8 mm eddy-current one on 5 m of coax, about 70 pF per metre. Our bridge reads 9 Ω and roughly 60 µH in open air; any coax plug will do. The monitor rack stays too, so the driver must match the old one:

- Supply is -24 V (-23 to -26 V) with common at earth; 12 mA at most.
- Output is negative: 7.87 V per mm, about -1 V at 0.25 mm gap to -17 V at 2.3 mm, for a steel shaft.
- Straight within 0.025 mm, and good to 10 kHz for vibration.
- It feeds 10 kΩ through up to 100 m of shielded cable, and must survive shorts.

A disconnected or shorted probe has to land clearly outside the normal range, never on a believable gap.

My worry is that coil, coax and oscillator all tune together. A few picofarads, or a box warming from 0 to 45 °C beside the turbine, can pass for shaft movement. I'd like that drift under 0.05 mm.

Volunteers calibrate against a micrometer stand, so give them trims that don't fight each other. No processor, please.
