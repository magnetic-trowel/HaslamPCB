# Laser-head board with DC to 100 MHz current modulation, for infrared and blue diodes

This mounts on the back of our external-cavity diode lasers and carries the diode itself. We lock the lasers by nudging their current, and the present board cannot run our 405 and 450 nm diodes: its modulation stage gives up once the anode passes about 2.4 V. Blue diodes sit near 5 V, some up to 7 V.

What arrives at the head:

- Bias current, up to 200 mA, from a quiet floating driver through about 2 m of shielded cable. The cathode may be grounded at the head.
- ±15 V on the same cable for the electronics, plus a 5 V enable, high while the driver is on.
- The correction signal on its own coax: ±1 V into 50 ohm, giving ±5 mA in the diode, sourcing and sinking.

The correction must work from DC, within 3 dB to 100 MHz, and less than 90 degrees late at 25 MHz. That has to hold for any anode voltage from 1.5 to 7 V and any dynamic resistance from 2 to 20 ohm. With the input terminated and quiet, the board should add less than 100 pA/√Hz above 10 kHz.

Every protection part loads the 100 MHz node, and so does the bias cable, which returns modulation late, as ripples.

A blue diode costs weeks of lead time and dies in nanoseconds. The diode must be shorted at the head whenever the cable is unplugged, the supply is missing or the driver is off, including when power vanishes suddenly. It must also survive reverse voltage and static at the connector. Releasing the short must not kick the diode. Please bring the anode and cathode sense back up the cable.

The head is temperature-stabilised to a millikelvin, so heat must be steady and small: under 0.6 W from the board, and no continuously powered relay coil.

The diode is a 5.6 mm can, in the centre of the board on the side facing the collimator, with everything taller than 3 mm on the other side. Pinouts differ between our diodes; solder links are fine. The board may be up to 50 x 50 mm. Connector choice is yours; we make the cables. Quantity ten.
