# Handheld arsenic meter for tube wells

Field teams decide whether a village well gets painted red, and colour-chart kits are least trustworthy right around the 10 µg/L line. This instrument should give a number from 5 to 100 µg/L in acidified well water, using a disposable gold strip, 10 mm wide with three contacts at 2.54 mm pitch: working, counter and silver/silver-chloride reference.

The chemistry sets the electronics. First we hold the working electrode near -1.6 V against the reference for one to four minutes while arsenic plates on. Hydrogen comes off too, so up to 2 mA flows, and the counter electrode may have to sit 3.5 V away from the working one. Then we rest at about -0.7 V and sweep to +0.4 V in 5 mV steps, at 0.2 V/s, or up to 1.2 V/s on low-capacitance strips. The arsenic shows as a small bump, tens of nanoamps for a poor strip near the limit, on several microamps of background. I want about 1 nA rms noise in the sweep. Every step also kicks a charging spike through the electrode's capacitance, anywhere from 1 to 20 µF, so when you sample matters as much as how finely.

A glitch or a moment of lost control at the changeover strips the arsenic before we have measured it. The loop must stay stable for any strip in that capacitance range, and a missing strip must be detected, not driven blindly.

The reference contact may be loaded by no more than 100 pA, at 40 °C in monsoon humidity. It is also where wet thumbs go, so the strip socket needs real ESD protection that does not leak.

A 3 V stirring motor (100 mA, 300 mA starting) runs while plating, at a repeatable speed, and stops for the sweep. It shares the battery, and the plating potential must not move with it.

One lithium cell, charged from USB-C, should last forty tests, about four hours of running in a working day. No measuring while on the charger. I need a small display, three buttons, storage for a season's sweeps, and USB to fetch them. The strip goes in at one short end, USB at the other, and the board fits a 70 mm wide hand grip.
