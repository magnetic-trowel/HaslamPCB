# Battery-fed constant-current source for stick welding in the field

Most repair welds on farm machinery are made in a field, far from a socket, and our group studies how they fail. We need a welding source that runs from a battery in the back of a pickup, behaves like a decent inverter welder, and lets us record what the arc was doing. This board is its complete power stage and control.

The source is a 16-cell LiFePO4 pack, 100 Ah, 58 V straight off charge and 44 V when low and loaded, on 2 m of cable. The load is a 2.5 mm coated electrode at 60 to 120 A, set by a front-panel knob. At 120 A the arc sits near 25 V, and a long arc can reach 35 V before it goes out. That is 3 kW out and roughly 70 A from the pack.

The arc is a difficult load. Metal droplets short it many times a second, so within a millisecond the output goes from 25 V to almost nothing and back, and at the end of a rod it goes open circuit. We want the set current held to 5 % on average, and recovery to within 10 % inside a millisecond after each short, with no peak above 200 A at any time. The welder holds two 5 m leads, sometimes left coiled on the ground, and whatever energy they store comes back at the board when the arc breaks.

Three behaviours matter to the person holding the rod:

- A hot start: about 30 % extra current for the first half second, adjustable or off.
- If the rod freezes to the work, output drops to a harmless current within a second so it can be snapped free.
- With no arc, the terminals idle at 12 to 16 V and full voltage appears only when the rod touches. People weld here in wet gloves.

The battery side has its own hazards. The pack gets connected live, by hand, sometimes backwards. Its protection circuit can also open in the middle of a weld, leaving the board with a running converter and nowhere to return energy. None of these should destroy anything, and ideally only a fuse needs replacing.

For the research we need arc voltage and arc current as two 0 to 5 V monitor signals, 20 kHz bandwidth and 2 % accuracy, for a battery-powered logger. They are of little use if they mostly show switching ripple.

A typical job is one minute of welding and one minute of chipping slag, repeated for an hour at 90 A, with a few rods at 120 A, in air up to 40 °C. At 93 % efficiency there would still be more than 200 W to remove at full output, so plan for a heatsink and a 48 V fan; the enclosure is ours and can grow to suit. Grinding dust is conductive and gets in everywhere, so please assume the fan brings some of it. Battery and weld cables arrive on M8 lugs, and the truck bounces.

The number of phases, switching frequency, controller, sensing method and any busbars or extra copper are open. We would rather bolt on copper than pay for exotic board layers. The pack, its charger and TIG welding are outside this job.
