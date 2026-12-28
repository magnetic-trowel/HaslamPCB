# 5 W DIN-rail supply for 120 to 480 V panels

No two switchboards are fed alike: 120 V single phase, 208 or 400 V wye, 480 V delta with no neutral, sometimes with a phase missing because a fuse has blown. We fit a gateway and a few sensors into them, and today we stock three supplies and a step-down transformer. We want one small unit that an electrician can wire to whatever is there and that keeps running if any two of its wires are live.

**Mains side**

- Four terminals: L1, L2, L3 and N. Power between any two of them, in any order, is enough to run at full load.
- 85 to 528 V AC between those two wires, 47 to 63 Hz. No range switch or jumper.
- Permanently connected, installation category III. Some 480 V deltas have one corner earthed, so a line can sit at the full 480 V to earth.
- Surges of 2 kV line to line and 6 kV line to earth, without damage.
- The panel can deliver 10 kA into a fault. A part that fails short must stay a small event inside our box.
- No earth terminal.

**Output side**

- 12 V, up to 0.4 A, within 5 %, for the gateway. It has a cellular radio, so its load jumps between 50 mA and 0.4 A.
- 3.3 V, up to 0.6 A, within 3 %, for the sensors.
- 5 W for both together, never more. One common return.
- Overload or a short on either rail recovers by itself.
- People touch these terminals and the 10 m sensor cables on them, so insulation from the mains must be reinforced for 480 V systems.

**Behaviour**

- Ride through a 20 ms dropout from 120 V at full load.
- Lose less than 1 W with nothing connected, at any input voltage.
- At least 70 % efficient at full load on 120 V, 65 % on 480 V.
- Work from -25 to 60 °C in a closed plastic box with neighbours tight on both sides. We expect ten years at 40 °C.

**Mechanical**

- Two-module DIN box: one board, 85 x 50 mm at most, with 28 mm of clear height above it.
- Mains terminals along one 50 mm edge, outputs along the opposite one. Screw terminals, 2.5 mm² wire.

**What we already know hurts**

At 480 V plus 10 % the rectified bus is almost 750 V, while at 85 V it is about 120 V and sagging between peaks. Common small offline switchers, including the start-up pin on many controllers, stop at 650 to 700 V. Our first prototype put two 450 V electrolytics in series and one of them failed after a month. Surge protection that ignores a healthy 528 V line still lets well over a kilovolt through before it clamps, and the switch sees that with its own turn-off spike on top. And the insulation gap takes a real bite out of a board this small.

The converter type, the way the output is regulated across the barrier, and how 3.3 V is derived are open. A custom transformer is fine at our volumes, about 2000 a year; please specify its windings and insulation. Two layers, please, and no fan, potting or microcontroller. A test house will certify it later, so choose mains parts that already carry approvals.
