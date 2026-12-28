# Four-channel recorder for tracking bats past a bridge

The recorder I used for bat surveys died last autumn and is no longer made. What survives is the expensive half: a folding frame with four 2 m arms and a weatherproof ultrasonic microphone head at the end of each. I want a new main board for it.

It has to say where a bat flew: over the bridge, under it or through the traffic. Software on a PC compares the arrival time of each call at the four microphones and rebuilds the path. Sound covers 0.34 mm in a microsecond, so I need all four channels sampled at the same instant, with leftover skew below 1 µs and, more importantly, the same every night.

**The heads.** Each takes 5 V at about 8 mA and returns a balanced signal, 100 ohm source, over 3 m of shielded cable with an A-coded 4-pin M12 plug: 5 V, signal +, 0 V, signal − on pins 1 to 4, shield on the shell. A loud close bat gives 1.5 V rms differential; the faint ones I care about, often near 100 kHz, are around 250 µV rms. Useful band is 10 to 150 kHz, sampled at 384 kS/s and 16 bits. I'd like the board's own noise under 80 µV rms across that band, referred to its input. Wind rumble below 10 kHz should not eat the headroom. One crushed cable must not take the other three heads down.

**Recording.** Four channels at that rate make 3.1 MB/s, or about 110 GB over a ten-hour night, so it records on a trigger. I expect calls to be present about 5 % of the time, which is some 55 GB over ten long nights, on one removable microSD card. The file has to include the half second before the trigger, and cards sometimes stall for up to half a second in the middle of a write. Neither may cost samples.

My old firmware is for STM32, so stay with a high-end part from that family. It must run the trigger on all four channels, write exFAT, keep the time through a battery change, and log air temperature from a small probe on a lead, since the speed of sound depends on it. USB-C is for setup and firmware. Otherwise a button and two LEDs, dark once armed.

**Power** is a 12.8 V, 12 Ah LiFePO4 pack, charged at home, 10 to 14.6 V, and sooner or later someone will connect it backwards in the dark. Ten nights of ten hours means at most 1.2 W average while listening, and about 1 mA from the pack while it sleeps through the day.

What worries me most is the card. It draws 100 to 200 mA in bursts exactly when a call is being captured, and my home-made attempt wrote its own card activity into the recordings as neat lines at 60 and 90 kHz. Anything that lands in the band looks like a bat to the software.

The old enclosure has a tray for a board up to 120 x 80 mm. Microphone cables come in along one long side, battery on the opposite side, and the card should be reachable with the lid open. Nights run from -5 to 30 °C with heavy dew. People handle the metal arms and the cables collect static in dry wind, so protect those inputs.

Converter, memory, supplies and layer count are up to you.
