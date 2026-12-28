# Survey rover head with its own LTE, for a school mapping club

The survey pole our students use for mapping footpaths gets its corrections through somebody's phone, which always wanders off. I want the modem inside the head.

The round board for our 140 mm plastic dome carries:

- a ZED-F9P, which our software expects
- a stacked L1/L2 ceramic patch, facing the sky
- a 23 dBm LTE-M or Cat 1 modem with its antenna, also inside the dome, and a nano-SIM the students can reach
- Bluetooth to a tablet, and USB-C for setup and firmware

We are in the US and need bands 13 and 14. That is the catch: twice those uplink frequencies lands at 1554 to 1596 MHz, across GPS L1, and the satellites arrive at about -130 dBm a few centimetres away. The fix must stay at centimetre level while the modem transmits at full power.

Metal placed lopsidedly around the patch shifts the point it really measures. Turning the pole on one mark should move the averaged answer by no more than 5 mm.

Power is an NP-F750 camcorder battery (6.0 to 8.4 V) underneath, on a contact plate wired to the board, charged elsewhere. It must last a ten-hour day, and pulling it out must not corrupt anything.

Lights for fix, network and battery, readable in sunshine. Expect drizzle and 0 to 40 °C.
