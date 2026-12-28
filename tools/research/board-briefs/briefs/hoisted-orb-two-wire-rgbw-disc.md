# Round light board for a hanging orb fed by its two suspension wires

My ceiling piece has 100 mm frosted spheres on winches. Each hangs on two bare 1 mm stainless wires, which carry both power and colour data. I need the board inside.

**Feed**
- 48 V DC ±5 % at the winch, a separate pair per orb.
- Up to 10 m of drop: roughly 18 Ω round trip when fully lowered, almost nothing when raised.
- Rolling contacts interrupt it at random for up to 5 ms. Either polarity.

**Light**
- RGBW LEDs on the board, both faces, 15 W total at peak.
- Peaks last 10 s at most; the average is about 5 W, because the sphere is sealed.
- Smooth fades to near black. No flicker to the eye or a phone camera, including during a contact break.
- When hot, dim gradually.

**Data**
- One way, down the wires, at least 40 colour updates per second.
- You choose the signalling, and state what my winch-end transmitter must produce.

**Mechanical**
- Disc, 85 mm maximum, hung upright from two wire clamps at its top edge. The clamps also carry the sphere, 300 g in all.

**Watch for**
- At full drop the wires can only deliver so much power. My last board dragged the line down at a peak and stayed there until I cut the power.
- LED dimming current flows in the same wires as the data.
