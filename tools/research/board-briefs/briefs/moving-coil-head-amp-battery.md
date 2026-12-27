# Battery head amp for a 3 ohm moving-coil cartridge

My cartridge is an old-fashioned low-output moving coil: about 0.25 mV at the usual 5 cm/s, from a coil of only 3 ohms. My phono stage wants a moving-magnet cartridge, ten or twenty times that. I have owned two step-up transformers. Both were lovely and quiet in one spot on the shelf and hummed everywhere else, so I would like a small active box that sits behind the turntable and replaces them.

It is a plain stereo voltage amplifier, flat, no RIAA. Gain of 20 or 26 dB, chosen by a switch, with the two channels within 0.2 dB of each other. Cartridges I might use run from 0.2 to 0.5 mV and 3 to 10 ohms; a hot passage or a scratch can be 20 dB above the rated level and must not clip. Input and output are RCA sockets, left and right, plus a binding post for the tonearm ground wire. The output goes through a metre of cable into 47 kohm with up to 300 pF across it. I'd like flat response within 0.5 dB from 20 Hz to 20 kHz, and loading selectable between roughly 30, 100 and 470 ohms and none.

**Noise is the whole point.** A 3 ohm resistor makes about 0.22 nV/√Hz all by itself. The amplifier should add no more than 0.3 nV/√Hz of its own, measured with a 3 ohm source, across the audio band above 100 Hz. That rules out nearly every op-amp as the first device. At this level a single stray ohm in the wrong place is a third of my cartridge. Large bipolar transistors, several JFETs in parallel, or something cleverer: I have no preference, as long as the parts are in production and I don't have to match them by hand. It has to stay that quiet once the box has warmed up.

Two warnings from people who have built these:

- No direct current through the coil. Under 1 microamp in steady state, and no charging surge through it when the unit is switched on or off or when the cells run flat.
- The input circuit is a hum antenna. Ten square centimetres of loop in a 0.1 microtesla mains field picks up about 40 nV, close to the entire noise of the amplifier over the audio band. The turntable motor and my integrated amp's transformer are both within half a metre. The tonearm wiring picks up radio as well, and big low-noise transistors will happily detect it, or oscillate by themselves.

Power is one or two rechargeable lithium cells, soldered-in holders or a pack on a connector, whichever you can justify. I want 20 hours of playing per charge at any gain setting. Charging is from USB-C at 5 V, power only, overnight is fine. While the unit is playing, the charger must be disconnected completely, its ground as well as its positive, because the USB supply will otherwise bring its own hum into the turntable ground. I also don't want any switching converter running during a record. Protect the cells against over-discharge and shorts, and stop charging properly when full. One small LED that says playing, low battery or charging is enough; count its current in the runtime.

The output needs muting while things settle at power-up, power-down and low-battery cutoff. The next box has another 40 dB of gain and then a power amp and speakers, so a volt of thump is not acceptable.

The case will be a small steel or mu-metal-lined box bought to fit the board, so the size is yours to set, up to about 160 x 100 mm; inputs at one end, outputs, USB and the switch at the other. Living-room temperatures only. No microcontroller, please, unless it is truly asleep whenever music plays. Two layers would suit my pocket, but choose four if the input benefits.
