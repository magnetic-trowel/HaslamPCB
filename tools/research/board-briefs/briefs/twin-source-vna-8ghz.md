# Two-port vector network analyser with a source behind each port, 10 MHz to 8 GHz

Above 3 GHz my present analyser leaks between its ports, and it has only three receivers. For the filters and small antennas I design at home that means I can't use TRL or unknown-thru calibration and I can't trust a stopband. Instruments that fix this start above 10,000 euros. I'd like to build one good board instead.

The architecture is the part I have settled. There is no port switch, because a switch good enough would need over 100 dB of isolation. Each port has its own synthesiser, and a third makes the local oscillator. Each port also has its own pair of receivers, for incident and reflected waves, so there are four coherent channels, all sampled together. A sweep drives one port, then the other. My control code already knows the LMX2594, so I'd prefer that for all three sources.

**What I'm aiming for**

| | 3 GHz | 8 GHz |
|---|---|---|
| Port-to-port isolation, lid on | 90 dB | 75 dB |
| Dynamic range, 10 Hz IF bandwidth | 100 dB | 85 dB |

I know those are ambitious for one board; treat isolation as the thing to spend money and area on. Port power of -10 dBm or better at 8 GHz is enough, and I don't need fine level control or harmonic filters. The directional bridges can have as little as 15 dB raw directivity, since calibration removes the rest, but they must work down to 10 MHz. I'm happy to fit ferrite-loaded coax by hand if that is what it takes. What calibration can't remove is drift: after an hour's warm-up I want a short at 6 GHz to hold within 0.05 dB over the next hour.

A 201-point sweep in both directions at 1 kHz IF bandwidth should take about a second. The PC does the calibration and display, so the board only has to tune, digitise, reduce the data and send it over USB. An FPGA or a fast microcontroller, your call. Please bring out a 10 MHz reference input as well.

Power is a separate 12 V, 2 A brick; I expect around 10 W in total. Its supplies need thought, because a converter harmonic that lands in the IF looks like a real signal.

The board will be clamped between two halves of a machined aluminium case. Internal walls separate the sections and the case is also the heatsink. I'll machine it from your board file, so mark where walls land and which chips it should touch. Others who have built these report the same surprises: the idle source and the shared LO feed both carry signal to the wrong receiver, and a gap under a millimetre around the SMA connectors was enough to spoil isolation. Put both test ports on one long edge, well apart, with USB, power and reference opposite.

Six layers and ordinary laminate are acceptable if the losses work out. No screen, no battery, no bias tees.
