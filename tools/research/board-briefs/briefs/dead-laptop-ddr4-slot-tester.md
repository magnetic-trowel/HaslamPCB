# DDR4 laptop slot tester that names the bad pin

My DDR4 slot card, the usual sort with a hundred-odd LEDs, has died, and I don't want another. In all my kitchen-table laptop repairs it only ever told me one LED was a bit dimmer than the rest. I want a card that says "DQ37 open" or "A5 shorted to its neighbour".

It plugs into a 260-pin DDR4 SO-DIMM slot in place of the memory, so the bottom edge has to follow the standard module: 69.6 mm wide, 1.2 mm thick, 0.5 mm pitch fingers on both faces, with the proper notches. Above the latches it can stick out as far as you need. Remember that the slot holds the card almost flat, a few millimetres above the motherboard.

**Laptop off.** Take a diode-style reading on every signal the slot carries on a non-ECC machine, about 130 of them, and compare each with others of its kind. Sort them into normal, open, shorted to ground or a supply, and shorted to an adjacent contact. A full scan should take under 10 seconds. The far end is a processor worth more than the laptop, so no pin may ever see more than 0.6 V of either polarity or more than 1 mA, even if the firmware hangs. Go higher and current leaks through the chip into its supply, and half the board starts to wake up.

**Laptop on.** Don't inject anything. Measure the 1.2 V, 2.5 V, 0.6 V termination, 0.6 V reference and SPD supplies to 1 %, at least once a millisecond. With no memory fitted some machines only try for a moment before giving up, so catch the peak and any sag. The card must work out for itself which state the laptop is in, and it must not load the bus or feed power into it, including when the card itself is unpowered.

Power is 5 V from USB-C, and the same port loads firmware. Results go on a small display, with two buttons to scroll.

The good and bad readings can be close, so leakage and resistance in all that switching mustn't blur them. Controller, switches and display are your choice. It doesn't need to test memory modules or run the bus at speed.
