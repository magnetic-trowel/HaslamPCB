# Camera and air-valve board for a 100 mm bean sorter

We are building a tabletop colour sorter for coffee and pulse co-operatives that now pick out black, sour and mouldy beans by hand. A vibrating feeder drops a curtain of beans 100 mm wide. One camera line looks at it, and air jets knock the bad beans into a second bin. Target throughput is 50 kg/h, roughly 90 beans a second. Camera, lights, decision and valves go on one board so a co-op can swap it as a unit.

**Limits fixed by the machine**

- Beans fall 0.3 m before the viewing line, so they pass at about 2.4 m/s. The nozzles are 40 mm lower, about 16 ms later.
- Each 1 mm of fall needs one exposure in red, one in green and one in near infrared. That is one line every 137 µs, about 7,300 a second.
- The sensor is a Hamamatsu S9227-04: 512 pixels, single analog video output, 5 MHz clock maximum. At full clock it needs 106 µs per line. The lens holder screws to the board around it.
- 32 nozzles, one valve each.

**What connects**

| Item | Detail |
|---|---|
| Supply | 24 V DC, 10 A industrial brick on a 2 m lead |
| Valves | 32 two-wire coils, about 18 Ω and 10 mH, 1 m leads to one manifold |
| LED bars | three colours, each a string of about 20 V, pulsed at up to 2 A for up to 60 µs per line |
| Network | 100 Mbit Ethernet to a small PC |
| Feeder | dry contact to stop it |
| Air pressure switch | 24 V input, stops the feeder |

The valves open in about 1 ms if they get close to 1 A, then stay open on 0.3 A. A normal shot lasts 5 ms. In a bad lot a third of them can be on together. Coil current must be gone within 0.5 ms of the end of a shot, or the jet takes the next good bean too. A broken or shorted coil should be reported by number.

The delay from a bean crossing the line to its valve being energised is set once per machine. After that it may not wander by more than 0.2 ms, network traffic included. The board decides alone; the PC only loads thresholds and records images, which needs the full 12-bit line stream over Ethernet, about 45 Mbit/s before overhead.

Image noise in a mid-grey bean should stay under 0.3 % of full scale with the valves firing. That is my real worry: on our bench rig every group of valves left a dark band across the next few lines, and good beans were rejected. The LED pulses are just as unfriendly, and their brightness has to repeat, since a dim flash looks like a dark bean.

If the logic hangs or is still starting, all valves and LEDs must be off.

The board sits upright behind a window, sensor side to the beans, in air up to 45 °C with no fan. Valve wiring leaves at the bottom, power and network at the top. Keep it within 200 x 160 mm, the size of the optical compartment.

Processor or FPGA, converter, LED drive, valve drive and where the coil energy ends up are your decisions. We can fit the sensor ourselves.
