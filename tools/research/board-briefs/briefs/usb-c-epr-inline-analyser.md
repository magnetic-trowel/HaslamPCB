# See what my USB-C charger and laptop are saying, up to 240 W

Can you make me a little board that sits in the middle of a USB-C connection and eavesdrops?

The open design I've been borrowing is only good to 20 V. I'm working with 240 W gear now, which means a real 48 V, 5 A contract running through the board for hours, with a 10 Gb/s drive still at full speed on the same link.

It should record every Power Delivery message in both directions on either CC wire (300 kbit/s), time-stamped, alongside the bus voltage and current. I'd love a thousand readings a second, whichever way the power flows, resolving 1 mA once averaged down to a hundred. Capturing current must never cost me a message; the old tool had that problem.

The data goes to my PC through a separate USB port, full speed is plenty, and that port powers the analyser. The link under test mustn't feed it, or notice it: under 100 pF extra on CC. It has to connect whichever way up anyone inserts things and keep passing everything with my PC unplugged.

Two things scare me. The 48 V pins sit right beside the CC pins, and a crooked plug will bridge them. And 5 A comes back through ground, while my PC offers it another way home.

Listening only, no sending. Chips and connector style are up to you.
