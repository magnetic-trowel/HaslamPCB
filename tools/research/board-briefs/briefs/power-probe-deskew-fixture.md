# Deskew and compensation fixture for voltage and current probes

We measure switching loss on GaN and SiC half-bridges. A few nanoseconds of mismatch between the voltage and current probes ruins the answer, so before each session we want to hang both on one small board, see two edges that truly happened together, and line up the scope channels.

**The step**
- Roughly 50 V and 2.5 A, switched into a resistive load. Pulse about 500 ns wide, repeating near 1 kHz.
- Both edges 5 ns or faster (10-90 %) with the clamp loop in place.
- With probes attached, the voltage and current midpoints coincide within 300 ps.
- Tops flat within 3 % from 20 ns after the edge until the pulse ends.

**Where probes land**
- A wire loop that a clamp-on probe closes around. The jaws need a free length of about 20 mm with 15 mm clear behind it. A thin Rogowski coil must fit too.
- A landing for a passive probe with its short ground spring, and two posts for the clips of a high-voltage differential probe.
- One BNC, 50 ohm, as a scope trigger.
- Passive probes ground through the scope, so their low side has to be at scope earth.

**Compensation output**
- A separate 1 kHz square wave, about 5 V, slow and flat enough to trim a 10x probe.

**Power and handling**
- USB-C, 5 V only, under 500 mA. No computer connection.
- Bench use, 15 to 35 °C. One button to stop the pulses while clamping on, one LED to show they are running.

**The difficulty**
- The loop the clamp needs is itself an inductor, 25 to 40 nH, and limits how fast the current can rise. An earlier homemade version gave a lovely voltage edge and a current that trailed it by 5 ns.
- Clamping on, or adding a 10 pF probe tip, must not move either edge by more than 200 ps.
- Average power is tiny, but the load sees about 125 W in each pulse.

You choose the switch, driver, load arrangement and exact voltage. No microcontroller unless it earns its place. Absolute amplitude only needs to be within 5 %; this is a timing tool.
