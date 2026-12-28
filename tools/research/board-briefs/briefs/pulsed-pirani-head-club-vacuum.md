# Hot-wire vacuum gauge head that lives on its tube

"Is it down yet?" is what new members ask every session at our club's two small vacuum systems, one for coating telescope mirrors and one for making valves. We'd like each section of pipe to carry its own gauge that answers, from open air to about 1e-4 torr, and that survives being switched on at the wrong moment.

The principle is a nice one to teach. A thin wire in the tube is warmed a little. Gas carries heat away, so the harder it is to keep warm, the more gas there is. Our tubes have a tungsten wire of 15 to 60 ohms cold, and four pins, two to each end of the wire. We never want the wire above about 100 °C. In air at full pressure it needs something like 70 mW to sit 60 °C above the tube wall. In good vacuum it needs well under half a milliwatt, and nearly all of that goes into the wire's own supports. At 1e-4 torr the gas accounts for only about half a percent of it.

That is where our breadboard version failed. The tube wall warming by one degree looked like 3e-4 torr of gas, and our electronics, sitting on the tube, did the warming. The board must live there all the same, because the wire's resistance has to be followed to a few parts in ten thousand and long leads spoiled that. So consider what your board does to the tube, what the tube does to your board, and how the wall temperature gets known.

We'd like the wire driven in measured pulses. That keeps the average heat down and supposedly reads better above 75 torr, where steady gauges go flat. At the low end the wire takes seconds to settle, so simple warm-up timing may not be enough there. Whether you time it, balance it or mix the two is your decision.

What would satisfy us:

- within 15 % from 1e-3 to 10 torr, and 30 % from there to atmosphere, after calibration
- within a factor of two at 3e-4 torr, with 1e-4 still distinguishable from zero for an hour after zeroing
- ten readings a second above 1 torr; one every five seconds is fine at the bottom
- curves for air and argon, and a zero button for use when the diffusion pump has done its work

The board is round, no more than 60 mm across, with a central four-way socket for the tube (1 mm pins at the corners of a 10 mm square). It slips into a short aluminium can, with the cable leaving from the far end. The pipework can reach 50 °C.

One cable, up to 20 m, carries everything: 24 V DC (anything from 15 to 28 V, and members do reverse it), RS-485 for up to eight heads on a line, and a 0 to 10 V output at one volt per decade for an old panel meter. The tube's metal shell is bolted to an earthed chamber, and the neighbouring apparatus includes a 5 kV glow discharge that occasionally arcs, so expect unpleasant spikes between cable and chamber.

If the wire breaks or a tube is unplugged, say so clearly on both outputs, never "perfect vacuum". A three-colour lamp visible through the can would please everybody: air, rough, good.

Please pick a processor with free tools, so students can change the firmware.
