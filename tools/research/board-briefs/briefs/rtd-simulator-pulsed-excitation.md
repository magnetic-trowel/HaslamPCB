# Pocket Pt100/Pt1000 simulator that PLC cards believe

My old Pt100 simulator is fine on transmitters with steady current, but on scanning PLC cards, which pulse the sensor for a few milliseconds, it reads degrees out before it settles.

For checking temperature loops I need a handheld that looks like a plain resistor, 10 to 4000 ohms, set by a knob in degrees or ohms and shown on a small display.

- Up to 400 ohms it must take 0.2 to 10 mA; above that, up to 1 mA. Either direction, steady or pulsed.
- Within 1 ms of the current arriving it should be right, and stay right with 10 m of cable attached.
- Within 0.1 ohm up to 400 ohms for currents of 0.3 to 3 mA, and 0.5 ohm above. At the low end that is 30 microvolts, so warm connections matter. All from 0 to 40 °C.
- Two terminals, each taking a pair of leads, for two-, three- and four-wire hookups.

The terminals must float: the card may hold them at any voltage up to 30 V from earth, even while I'm charging over USB-C. Sooner or later I will clip it across a live 24 V loop, either way round. It should survive that indefinitely.

One lithium cell, 20 hours of use. Switched resistors or electronic, I don't mind. Show hundredths of an ohm on the Pt100 range.
