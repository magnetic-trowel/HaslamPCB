# Receive-only 433.92 MHz HAT for cheap weather sensors

My house is full of cheap wireless thermometers, a rain gauge and some door contacts on 433.92 MHz. A USB software radio picks them up now, but it runs hot and keeps a processor core busy. I'd like a Raspberry Pi 5 HAT+ that does only this job and never transmits.

The sensors send short bursts at 1 to 10 kbit/s, mostly on-off keyed, a few FSK. They are cheap, so expect them up to 75 kHz off frequency. Every maker uses its own format, so I don't want the radio to decode packets: give me the raw sliced data on one GPIO, and my software will time the edges. The Pi should also be able to read signal strength and switch between OOK and FSK.

The aim is usable data at -105 dBm. In a 200 kHz bandwidth the thermal noise is already -121 dBm, and the board sits about 16 mm above a computer full of clocks, with a noisy 5 V rail and Wi-Fi alongside. That worries me more than the choice of receiver.

An edge SMA for an outdoor antenna, please, or a soldered quarter-wave wire for people without one. Someone will touch either.

It should follow the HAT+ rules, including the ID EEPROM and surviving 5 V present with 3.3 V off, and leave the fan and camera connectors reachable. Two layers if you can.
