# USB vector generator with true analog ramps

This board draws vector-arcade graphics on an oscilloscope in XY mode, or on a converted home vector console with its own deflection amplifiers. The usual hobby boards step a DAC along every line. You see the dots, and busy screens run out of time. I want each line drawn as the old machines did it: load a slope and a duration, then let a pair of integrators sweep the beam while a third channel sets brightness.

The host sends line lists over full-speed USB. The target is 1000 lines at 40 frames a second, so 25 µs per line on average, including jumps and settling. My line format is 8 bytes, or 320 kB/s. Firmware is started on an RP2040, so keep that; it should hold two frames and repeat the last if the host stalls.

Outputs are three BNCs on one edge. X and Y are ±5 V, switchable to ±2.5 V, into high-impedance inputs through up to 2 m of 50 or 75 ohm coax. Z is 0 to 5 V on the same cable, at least 64 levels, with polarity selectable because scopes disagree about which way is bright. The fastest drawn stroke is full screen in 10 µs, and a blanked full-screen jump should settle within the same time.

Accuracy is what makes or breaks it. After 50 chained strokes, the end of a closed shape should meet its start within 0.1 % of full screen, or 10 mV on the large range. Integrator leakage, charge from the switches, offset, and any difference between X and Y start and stop times all appear as gaps or little hooks at corners. A shared scale error is harmless; a mismatch bends diagonals. How you re-zero, and how often, is open. Blanking should follow beam motion within 30 ns, otherwise every line gets a bright dot or a missing end.

If the ramps stop for any reason, the beam must blank without waiting for firmware. Deliberate dots last a few microseconds; a parked bright spot burns phosphor.

Power is the same USB port, 5 V at 500 mA, so the bipolar analog supplies are made on board. Their ripple shows as fuzzy lines. No yoke driving and no high voltage here.
