# On-state voltage clamp for a GaN double-pulse rig

A 650 V GaN transistor's on-resistance rises just after blocking 400 V, and our student team is measuring how much. At 10 A a 50 mΩ part drops 0.5 V. A scope set for 400 V can't see that, so we need a small board that hides the high voltage and passes only the drop.

- Input: drain and source of the low-side transistor, blocking up to 450 V in use and 650 V on overshoot, falling at about 50 V/ns. It can ring to -5 V.
- Output: 0 to 3 V of drain voltage, halved, into a 50 ohm scope input on a BNC or SMA. The transistor's source is at scope ground.
- Within 1 % of the true value (5 mV on 0.5 V) 200 ns after the drain falls, and within 2 mV from 1 µs to the end of a 20 µs pulse. Published clamps take 120 to 275 ns.
- Less than 10 pF added to the drain at 400 V.

Whatever blocks the voltage warms up, stores charge and drops a voltage of its own, and all three look exactly like on-resistance. We can zero it before a run, not between pulses.

It runs from a 5 V USB power bank and solders straight onto the rig. Pulses come a few per second.

Two layers, and parts must stay under 60 euros.
