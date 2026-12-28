# Preamplifier for a 1 cm² SiPM, submerged in liquid nitrogen

The sensor and first amplifier of a light detector have to share one board at the bottom of an open nitrogen dewar, both at 77 K. It is a student project, and success is single photons separating clearly in a histogram at the warm end.

The sensor is a bare 10 x 10 mm silicon photomultiplier die. We glue its back contact, the cathode, to a gold-plated pad with conductive epoxy and wedge-bond the front. Cold, it looks like 4.2 nF in series with about 60 ohm. One photon releases around 0.2 pC: a spike a few nanoseconds long, then a tail of roughly 500 ns that holds most of the charge. We digitise and filter afterwards, and want a single-photon signal-to-noise of at least 20 after filtering, with linear response up to 200 photons at once.

We have in mind the LMH6629: it is silicon-germanium, and others have run it at 77 K. They warn that on 3 V it fades below about 160 K, and it gets faster as it cools, so a circuit that behaves on the bench may oscillate in the dewar. Input bias current also drops from 15 µA to almost nothing, moving the DC level. Each board must still work well enough warm to be checked before dunking.

Two metres of thin cable come up to the warm flange:

- signal, 50 ohm coax, terminated at the far end
- sensor bias, 20 to 40 V at microamps, filtered on the board
- a clean amplifier supply, single voltage, your choice
- a test-pulse coax that injects a known small charge and adds no noise when unplugged

Stay below 60 mW cold, so bubbles don't drift across the sensor.

Choose every part for the cold. Many ordinary ones change value or stop working down there, and nobody specifies them for it, so say what you relied on. Boards will be dunked at least fifty times, and large ceramic parts can crack as the laminate shrinks.

The dewar neck limits the board to 25 mm wide; 60 mm long is fine. The sensor has its face of the board to itself near the bottom end, cables leave from the top, and two holes take nylon screws. No LEDs.
