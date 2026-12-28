# Balanced photodetector that can see shot noise

You've built more low-noise things than I have, so tell me if any of this is daft. I help with the optics bench at our university physics club, and we want to do a proper homodyne experiment: split a laser on a 50/50 cube, put each half on its own photodiode, subtract, and see the quantum noise that's left. I've tried two separate amplifiers and subtracting on the scope, and all I ever see is the laser's own noise.

The photodiodes will be a pair of Hamamatsu S5971. I have a bag of them and will solder them by hand. The laser is 780 nm and each diode gets about 1.8 mW, so close to 1 mA each. By my sums 1 mA has 18 pA/√Hz of shot noise and the two together make 25. I'd like the electronics to be 10 dB under that, so below 8 pA/√Hz referred to the photocurrent, from 10 kHz to 50 MHz. The top end worries me, because the amplifier's voltage noise works against whatever capacitance hangs on its input, and there are two diodes on it.

Subtraction has to be good too. I can balance the DC with a waveplate, but the laser noise only cancels if both sides respond alike. I'm hoping for 40 dB of cancellation at 1 MHz and 30 dB at 50 MHz. By my reckoning 30 dB up there allows only about 100 ps between the two paths, some of which the optics will use.

The mechanical bit is fixed, sorry. The beams arrive parallel, 20 mm apart, at the same height. Both diodes face out of the same side of the board, level with each other, through two holes in the lid of a small die-cast box. The board can be up to 80 x 55 mm. I know 20 mm is far for the shared point to stretch, but the mirrors won't go closer.

Connections, all on one short edge if possible:

- **RF out**, SMA, 50 ohm, to a spectrum analyser. Ours has a noise floor of about -145 dBm/Hz, so the shot noise from 2 mA total should come out at -135 or higher.
- **Two monitor outputs**, SMA, one per diode, 1 V per mA, DC to a few kHz, good to 2 %. These are for aligning.
- **Power**, ±12 V from the bench supply on a three-way locking connector. It also feeds a stepper driver and somebody will eventually plug it in backwards. Up to 100 mA per rail is fine.

While we're aligning, one beam is usually blocked, so the full 1 mA of either sign lands on the amplifier with nothing to cancel it. It shouldn't be damaged or latch up, and should come back by itself within a second. In normal running the leftover DC could be 50 µA, and the RF output should still be clean. Whatever you add to carry that DC away, or to read the monitors, sits right on the most delicate point in the circuit, and that's what I can't work out how to do quietly.

One more thing: there's an 80 MHz acousto-optic driver putting out 2 W about half a metre away.

Choice of amplifier, how many stages, and the diode bias are yours. Four layers is OK. No micro. A test input for injecting a small signal without light would be lovely if it costs nothing in noise.
