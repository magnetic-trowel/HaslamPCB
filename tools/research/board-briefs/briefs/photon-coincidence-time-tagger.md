# Eight-channel time tagger for a photon-counting teaching lab

Our students measure coincidences between single-photon detectors, but commercial taggers cost more than the bench. We need a board that timestamps pulses on eight inputs and streams every tag to a PC, where our software does the correlating.

Inputs arrive on 50 ohm coax with BNC plugs, pulses 10 ns or longer. Some detectors give positive TTL pulses, up to 5 V into the termination; others give NIM pulses, 0 to -0.8 V. Each input needs its own threshold, set from the PC between -1 V and +2.5 V, and must survive a steady ±5 V.

The figure of merit is the spread in time difference between two inputs fed the same clean 1 V/ns edge: below 30 ps RMS, including slow wander over a one-minute run. At that slope a millivolt of noise on the signal or its threshold costs a picosecond, and slower detector edges cost more. A tagger we borrowed showed jitter at audio frequencies that its builders blamed, without proof, on a supply rail. Another picked up its own PC interface bus.

Each detector can reach 5 million counts per second, all eight at once, without lost tags. We want a 10 MHz reference input so two units can share a clock.

We write our own gateware for AMD Artix-7. Power is a 12 V desktop adapter. Coax goes at the front, everything else at the back.
