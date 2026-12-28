# Clip-on 2.4 GHz node that behaves the same on every machine

Every one of our few hundred equipment cabinets has a four-wire bus (12 V, ground and an RS-485 pair at 115.2 kbit/s) with up to five devices on it. The board is a radio node that clips onto any of those buses and sends readings to a gateway over Bluetooth Low Energy.

Our current node works on the bench and disappoints on site. Range is fine on one cabinet and half that on the next, though the nodes are identical. We think its printed antenna was tuned with the node's own small ground, and clipping it on attaches somebody else's circuit board and up to 3 m of cable. Every failure is a van visit.

So the main requirement is sameness. Bare on a battery, clipped to a small device, or clipped to a full bus with 3 m of wire, total radiated power and receive sensitivity should stay within 3 dB across 2400 to 2483.5 MHz. The bus ground must still work for supply and data; how you stop it being half the antenna is the design problem.

Noise must not cross either way. Some neighbours put 200 mV of switching hash on the 12 V line, and it mustn't reach the receiver. Nor may radio bursts upset the other devices.

Fixed points:

- Supply is 9 to 15 V at the clip. The node may average 10 mA and peak at 40 mA.
- It is clipped on live by technicians in gloves, so expect static, contact bounce and pins that mate in any order, now and then backwards. It must never hold the data pair down, powered or not.
- The bus side is a 4-pin, 2.54 mm header in the order 12 V, A, B, ground; our mating socket goes on one short end of the board.
- Board no larger than 50 x 25 mm, in an ABS shell. The host's metal can start 5 mm beyond the connector.
- Firmware exists for Nordic's nRF52 family. Chip or module.
- Printed antenna, no external whip. Leave us a way to check the antenna match and transmitter power with a cable.
- Two status LEDs, a programming pad set, -20 to 60 °C.
