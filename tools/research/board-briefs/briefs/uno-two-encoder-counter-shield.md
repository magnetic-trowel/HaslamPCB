# Two-encoder counter shield for an Arduino Uno

Our packing line has shaft encoders 20 m from the panel, and an Uno that loses count whenever the sketch is busy. I need a shield that counts in hardware, with a 32-bit position the sketch can read any time.

Two encoders, A and B channels each, up to 500,000 counts per second with every edge counted. Some are 5 V balanced line-driver types, others are 24 V push-pull with one wire per channel. They get swapped, so both kinds' signals go to the same screw terminals. Separate 5 V and 24 V supply terminals are fine. A type jumper per encoder is fine. Getting it wrong may give no count, but must not burn anything. The balanced type wants its cable terminated.

The panel gives 24 V. 24 V encoders run straight from it; the 5 V ones need up to 100 mA each. The Uno runs from its own USB lead, and either supply may come up first.

When someone opens the serial monitor the Uno restarts. The count must survive that. After a real loss of power, the sketch must be able to tell the count is no longer valid.

An unplugged encoder cable must light a red LED and set a flag the sketch can read, even with the shaft standing still.

Uno R3 shield outline, terminals clear of the USB socket. Motor drives share the cable tray.
