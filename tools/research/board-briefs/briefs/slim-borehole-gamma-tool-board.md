# Counting board for a slim borehole gamma tool

This board goes down water wells, and sometimes uranium prospects, to log natural gamma. It sits in a pressure housing behind a sodium iodide crystal on a ten-stage photomultiplier, makes the tube's high voltage, counts pulses and talks to the surface.

The housing bore is 32 mm. The board can be 28 mm wide and up to 180 mm long, detector wires at one end, cable at the other. That leaves the grounded steel wall about 2 mm from both long edges, and tall parts fit only along the middle. An insulating sleeve is allowed. Potting is not, because we repair these.

**High voltage.** Settable from 900 to 1300 V, feeding a 30 megohm divider in the tube base, so roughly 40 µA. Polarity is your choice. Tube gain follows about the seventh power of voltage, so I want the setting held within 0.3 % from 10 to 85 °C, using a stored correction if necessary. The tube and crystal drift with temperature too. Measure temperature near the detector end so that our calibration can shift the threshold to follow.

**Pulses.** At a typical 1100 V, about 15 pC at 60 keV and up to 700 pC at 3 MeV, decaying in a quarter microsecond. The counting threshold should be adjustable from about 30 to 200 keV. Clean sand gives a few tens of counts per second; ore, 20,000, where I would accept 5 % lost. With the high voltage on and the tube disconnected, the board should produce no more than one false count per minute. The high voltage has to leave by the same end the pulses come in, and small corona discharges look exactly like gamma rays.

**Cable.** Four conductors, 300 m, about 25 ohm each. One pair brings down 48 V DC. The other carries data, your choice of signalling (we build the surface end); ten count totals per second, plus voltage and temperature, is enough. Keep the tool under 1.5 W. The winch slip rings are noisy.

Settings must survive power loss and be changeable from the surface. The tool gets knocked against casing all day, so no heavy part may hang on its solder.
