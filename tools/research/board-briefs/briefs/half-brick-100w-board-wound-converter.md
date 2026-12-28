# 48 V to 12 V, 100 W isolated converter with board-wound magnetics

The radio head of our rooftop link needs 12 V, but the mast gives us telecom-style 48 V from a battery-backed rack. We are a student team with one semester and one paid board run left, and we want to make the converter ourselves: a flat module about the size of a commercial half brick, 61 x 58 mm at most, that bolts to the aluminium lid of the radio.

The rule that shapes everything is no hand-wound parts. The main transformer and the output inductor must have their windings in the board's own copper, with standard planar ferrite cores pushed through slots and clipped or glued on by us. Last year we wound transformers by hand and no two behaved the same. A small bought-in surface-mount transformer or coupled inductor for bias or signals is fine.

What it has to do:

- Input 36 to 75 V DC at the module, floating with respect to the radio. It arrives over 25 m of 1.5 mm² cable and gets hot-plugged; lightning protection is fitted ahead of us. Full power is needed at 36 V, which is a bit over 3 A. Below about 33 V it should shut off cleanly and not chatter as the cable voltage recovers.
- Output 12 V at 8.3 A continuous, within 2 % over line, load and temperature, with less than 120 mV peak-to-peak ripple. A 2 A to 6 A step when the transmitter keys should stay within 5 %.
- 1500 V DC basic isolation from input to output, and from both to the lid and fixings.
- 92 % efficiency or better at 48 V and full load, which still leaves nearly 9 W to get out through the lid.
- Overload and short-circuit protection that recovers by itself, plus remote on/off: a contact closing to input negative turns it on.

The radio's 12 V rail has 4700 µF on it, and a small standby supply may already be holding it up when our module starts. Starting must not pull that rail down. Our last one did exactly that and reset the radio.

Our budget stops at six layers with 2 oz copper, ordinary FR-4, no blind vias. We first wanted 200 W, but by our sums the windings at 16 A would need ten or more layers. Even at 8 A the turns of both windings, the insulation between them and the heat all want the same layers. The laminate between primary and secondary is itself the safety barrier. The slots for the core cut through all of it, with bare ferrite standing in them.

The lid runs from -20 °C in winter to 65 °C in summer sun. One face of the module goes against it through a thermal pad, so whatever makes the heat must have a route to that face, and the cores must not stop the pad touching. Total height is 13 mm. Input goes at one short end and output at the other, on through-hole pins or solder lugs good for the current, with four M3 fixings.

Topology, switching frequency, core shape, turns and feedback method are yours, and we need no microcontroller. Please tell us which cores to order, with any gap, and give us test points for the switching waveforms on each side of the barrier.
