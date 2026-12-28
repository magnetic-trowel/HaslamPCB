# Ethernet and power down an old phone pair

There's a disused telephone cable buried between my house and the barn, 600 m, one good twisted pair of 0.5 mm copper. I shorted the far end and measured 105 ohms round the loop. I want a network camera out there without digging.

As I understand it, 10BASE-T1L manages 10 Mbit/s that far, with power on the same two wires. I'd like one PCB, built two ways. The house one plugs into an ordinary 802.3af PoE switch port (10/100/1000) and runs from that alone. The barn one gives me an RJ45 for the camera and 12 V at 200 mA continuous on a terminal block. The phone wire lands on a pluggable screw terminal at both ends.

By my sums the wire can never deliver more than about 5.5 W from 48 V. What worries me is the barn end starting up: if it grabs too much, the voltage sags and never recovers. It must come up by itself after a power cut.

The other worry is lightning. The cable is shallow and the barn has its own earth rod.

Nobody knows what the cable is really like, so I want the board to show whether the link is solid or barely hanging on, without a laptop.

It'll see -20 to 50 °C in plastic boxes. Fixed settings, nothing to log into.
