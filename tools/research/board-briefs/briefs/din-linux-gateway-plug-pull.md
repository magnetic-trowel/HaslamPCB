# Panel gateway that doesn't mind the breaker being thrown

The hobby computers people put in pump station panels all die the same way: somebody throws the breaker, the storage is scrambled, and I drive two hours to swap it. I need a proper one for the DIN rail.

It runs Linux from soldered-down eMMC, with 512 MB of memory. The software lads already have an image for the TI AM3358, so stay with that processor.

**Connections**
- Supply: 24 V panel feed, anywhere from 9 to 36 V, with contactors banging on the same feed. Somebody will wire it backwards.
- Two RS-485 ports, up to 115,200 baud, on runs of several hundred metres to other buildings. Each is isolated from the panel and from the other.
- Two separate 10/100 Ethernet sockets, plant and office.
- A USB host socket for memory sticks and a serial console header, for servicing.
- Lights for power, running and reserve charged.

**When the power goes**

The box carries its own reserve, no batteries. It uses about 4 W working, and I want 5 seconds at that load, still there after five years in a cabinet averaging 40 °C and touching 60 °C in summer. Linux must hear about the loss straight away, then finish writing and shut down.

The awkward cases are the killers. Power comes back halfway through the shutdown. It flickers five times in a minute. It goes off again before the reserve has filled. Each time it must end up either running properly or fully off, then restart without anyone visiting. The processor is fussy about the order its supplies come up and go down, and that includes the very end when the reserve runs dry. Live field wiring mustn't feed back into a dead box either.

The box must never pull more than 15 W, filling included. Two minutes to fill is fine.

The clock must keep time through a year unpowered, on a coin cell I can change.

The case is six modules wide, 105 mm, with no fan. Field wiring on pluggable screw terminals along one long edge, network and USB on the opposite one. How you store the energy and switch over to it is your business.
