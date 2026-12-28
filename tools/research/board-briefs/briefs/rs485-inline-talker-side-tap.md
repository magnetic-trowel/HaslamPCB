# In-line RS-485 tap that shows which side is talking

Half my call-outs on Modbus and BACnet heating controls come down to a device answering when it shouldn't. A sniffer shows the bytes but not who sent them, so I pull wires one controller at a time.

I want a tap I can cut into the trunk at any point. Two sets of screw terminals, LEFT and RIGHT, each A, B, common and shield. It passes the bus through, decodes it, and tags every byte as coming from the left or the right.

My thinking is that current through a small series resistance tells you the direction. A minimum-strength driver gives 1.5 V, so a 120 ohm terminator beyond the tap draws only 12.5 mA; across 1 ohm that's 12.5 mV. The sign flips with the data as well as with the side. Meanwhile both wires are swinging by volts at the bit rate, on top of a common mode anywhere from -7 to +12 V. If a trace of that swing leaks into the current reading it looks just like a talker, always on the same side.

It must:

- handle 9.6 kb/s to 1 Mb/s, rate and parity set over USB, with the side decided inside every bit
- mark a byte "unclear" if the sides disagree within it, or if there is too little current to judge, as on an unterminated stub
- never drive the bus, add no more than 2 ohms per wire, and load it like one receiver at most
- pass traffic untouched with its own power off

It runs from the cabinet's 24 V, AC or DC, or from USB alone when I'm at a laptop. USB-C streams the tagged bytes with timestamps good to 10 µs. A microSD card records the same when I leave it for a week. LEDs for left, right and unclear.

The bus must be isolated from both USB and the 24 V supply, because the far end of a trunk can be earthed in another building. The 24 V transformer and my laptop may be earthed too. Someone will also land 24 V AC on the bus terminals. The tap must survive.

DIN rail housing, screw terminals on the two long edges, 0 to 50 °C.
