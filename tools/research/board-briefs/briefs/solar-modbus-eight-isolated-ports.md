# Eight-port isolated RS-485 to Ethernet gateway for solar sites

A small ground-mounted solar farm, six to ten cabinets around one field, is a museum of Modbus: two makes of inverter, a tracker controller, a revenue meter, a weather station. Half of them arrive fixed at address 1, and no two agree on baud rate. Today we use a daisy chain of single-port converters. I want one DIN-rail unit that gives every device family its own bus and presents the lot to the site computer as Modbus TCP.

Interfaces:

| Port | What it is |
|---|---|
| 8 x RS-485 | two-wire half duplex plus common and shield, 1200 to 115200 baud, any parity, each port set independently; pluggable screw terminals for 1.5 mm² wire |
| 1 x Ethernet | 10/100, RJ45, up to 80 m to the site switch |
| 24 V DC in | from the cabinet supply, 18 to 32 V, pluggable |
| 1 x USB-C | service port for set-up and recovery, used with the cover open |

Each bus can be 600 m long with up to 32 devices, some of them old and heavy loads on the line. Termination and idle bias are needed on some ports and not on others, and must be selectable per port without a soldering iron. We are always the master.

All eight ports have to work at the same time, not take turns. At 9600 baud a full register read occupies the wire for nearly 300 ms, so a gateway that polls one port after another is useless to us. Turnaround matters too: some meters answer within about 2 ms of our last stop bit, and if the driver is still holding the line we lose the first byte. I would like less than 5 ms added between a TCP request and the start of the serial frame when the port is idle, with at least four TCP clients connected.

The isolation is the reason for the board. Cabinets sit on their own earth rods, and during a storm or an inverter ground fault they can differ by a hundred volts or more. Every RS-485 port must be isolated from the other seven, from the 24 V input and from Ethernet: 300 V rms continuous and 2.5 kV rms for one minute, with creepage for pollution degree 2 inside the housing. That applies between neighbouring terminal blocks as well as across the isolators. The ports only ever connect to the low-voltage communication terminals of other equipment. This is not a barrier against the array's DC, and nobody should be led to think it is.

Each port therefore needs its own floating supply, and those are what I would worry about most. A terminated bus with the driver on draws 50 to 80 mA at 5 V, so eight at once is up to 0.64 A on the far side of the barriers. The unit must carry that continuously. A shorted cable on one port must not pull the other seven down. We tried a prototype built from eight little converter modules. It worked, and it failed radiated emissions badly between 30 and 200 MHz as soon as cables were plugged in: every supply pushes switching noise through its barrier capacitance, and the floating bus cable on the other side is a 600 m antenna. This one has to pass EN 61000-6-4 with all eight cables attached, without a ferrite on each lead.

Surge is the companion problem. The long runs leave the cabinet, so allow for 1 kV line to earth and 500 V between lines on every port, and for a wiring mistake that puts 24 V across a pair for a day. A floating port has no obvious place to send surge current. We can offer a DIN-rail earth or an earth terminal, but whatever you connect there must not quietly defeat the isolation.

Total consumption should be below 8 W with everything transmitting. The unit sits in a sealed steel cabinet in full sun: -25 to +65 °C around the housing, no fan, and it should run ten years without attention. I'd rather not have electrolytic capacitors near the warm parts.

It goes into a nine-module DIN housing, so the board is limited to 155 x 86 mm. Terminals come out on the two long edges, four buses on each, because that is where the wiring ducts run. Ethernet, power and the lights can go wherever that leaves room, as long as they can be reached or seen with the unit on the rail. We need a transmit and a receive light per port, readable from a metre away, since that is how our electricians fault-find.

Four layers is what I expect to pay for. The serial isolation parts, the way the eight supplies are generated, the processor and the protection scheme are open. Cloud connection, Wi-Fi and data logging are not wanted.
