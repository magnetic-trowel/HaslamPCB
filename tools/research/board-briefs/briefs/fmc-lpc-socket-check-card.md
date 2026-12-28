# FMC LPC socket check card

A badly soldered mezzanine socket should be found before a customer's expensive card goes into it. This is the sacrificial card that checks each FPGA carrier we build, ten at a time: a standard single-width module (69 x 76.5 mm), no processor.

All 34 LA pairs return, pair to pair, for walking single-ended patterns and later LVDS at 800 Mb/s. The transceiver lane and JTAG loop back too. The transceiver reference clock needs a real LVDS clock from the card; so do the user clocks when the bank supply is 1.8 V or more. Fit the usual ID EEPROM.

Every open signal contact and every bridge between neighbouring contacts must give a failure, so which pair returns on which matters.

Lamps, readable from above with the card seated, show each supply within 5 %: 12 V, 3.3 V, 3.3 V auxiliary (20 mA maximum, so go easy) and the adjustable bank supply. That last one is 1.2, 1.5, 1.8, 2.5 or 3.3 V by carrier, and I can tell the card which. Nothing on the card may pull a bank signal above it.

A button loads the main rails for about two seconds, however long it is held: 1 A on 3.3 V, 0.5 A on 12 V, 0.5 A on the bank supply at any setting. That is up to 11 W beside a fine-pitch connector, and people will press it repeatedly.
