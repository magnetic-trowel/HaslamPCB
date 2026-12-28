# Four-channel AC-excited strain amplifier for the welding shop

A welding jig distorts while the weld is being laid, and I want my fabrication students to watch it happen on the big screen, so they believe me about clamping and sequence. We glued foil gauges to the jig and tried a DC bridge amplifier. Every arc strike looked like a load, and the heat made thermocouple voltages at the joints that crept along like real strain. So I'd like an instrument that excites the gauges with a sine wave, about 5 kHz, and only listens at that frequency.

There are four channels. Each takes a single 350 ohm gauge on three wires, with the rest of the bridge on your board, and it should also accept a full 350 ohm bridge with sense wires for the load cell we own. The cables are 30 m of shielded multicore along the shop wall. Any locking connector a gloved student can change will do.

With 2.5 V RMS on the bridge, one microstrain is about 1.25 microvolts at the carrier. What I'm after:

- range of ±2000 microstrain, plus room for a badly balanced gauge
- noise under 1 microstrain RMS with the welders off, and disturbance under 5 while they run
- strain from DC to 500 Hz
- zero drift under 5 microstrain over a two-hour class, once warm

The thing that worries me is the cable. Its capacitance, around 3 nF per run, sits across the gauge, and at 5 kHz that makes a signal a quarter-cycle out of phase that I work out to be about eight times bigger than full-scale strain. It mustn't overload the input, and it mustn't leak into the reading when the cable warms up or gets moved. Whether you cancel it, reject it by phase or do both is up to you, but show me its size for each channel, because a jump there tells me a cable is damaged.

All four carriers have to be locked together. The cables lie side by side in one tray, and two that differ slightly would beat and look like slow strain. I'd also like to move the carrier a few hundred hertz from the computer, since some of our welders put out harmonics near 5 kHz.

The box is bolted up near the welding bay, 0 to 50 °C and dusty, and runs from the shop's 24 V DC line, which I've seen anywhere from 18 to 30 V with spikes. The jig is clamped to the welding return, so it jumps by some volts against the building's earth whenever an arc starts. The gauges are insulated from the steel, but there is capacitance through the glue and the shields. For that reason the measuring side needs isolating from both the 24 V and the network. The four channels can share one ground.

Results go over 100 Mbit Ethernet to the classroom PC: all four strains and the out-of-phase parts, at 2000 readings a second. Add a shunt calibration I can trigger from the PC, a zero button, and a light per channel for "open gauge or overload".

The size isn't critical; about 160 x 100 mm suits the box I have, with gauge connectors along one long side and power and network on the other. Four layers is fine. Analog outputs and a display aren't needed.
