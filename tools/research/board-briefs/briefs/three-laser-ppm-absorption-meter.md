# Three-wavelength laser photometer for ppm absorbance changes

I'm building a photometer that watches a liquid sample at only three wavelengths, looking for changes in transmission of a few parts per million while a reaction runs. My optics work, but with every beam blocked, my breadboard still reports a signal.

Three laser diodes (660, 785 and 850 nm) shine through one cuvette. All three have their cathode tied to the can, and the cans touch the metal optical plate. They need at most 2.6 V, reach threshold near 30 mA and must never exceed 80 mA. Each wants a steady bias plus a sine of up to 20 mA amplitude, between 1 and 10 kHz, at a different frequency per laser because stray light reaches the neighbouring detectors. A pick-off sends part of each beam to a reference photodiode, so there are six silicon photodiodes, each giving 20 to 100 µA. Drift in laser power should cancel between a signal diode and its reference.

What I'm after, per wavelength:

- noise in the signal/reference ratio of 1 ppm rms with 10 s averaging
- drift below 10 ppm over ten minutes, at a room temperature steady to 1 °C
- with the beams blocked, a reading below 5 ppm of the normal signal, whether the lasers are driven or not

That last one is hard. A 1 ppm change is about 25 pA of photocurrent, and the laser current is nearly a billion times larger, at exactly the same frequency. Averaging won't remove whatever creeps across.

My AD9833 synthesisers can stay or go. Detection can be analogue or digital. Ratio results go to a PC over USB ten times a second, with a mode that streams raw detector samples. The PC's ground is filthy, so keep it off the measurement. Power is a 12 V, 1 A plug-in brick.

The beams are nearly invisible. A lid switch and a key switch must each cut laser current in hardware, and nothing should spike the diodes at power-up, reset or a pulled cable.

Lasers sit on 100 mm leads at one end of the board and photodiodes on 150 mm coax at the other. It bolts under the metal plate, which is 160 x 100 mm.
