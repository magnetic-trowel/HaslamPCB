# Handheld finder for broken wires in van looms

A delivery van off the road for a wiring fault costs our workshop a day, and most of that day is spent stripping tape off a good loom to find one broken wire. We look after 40 vans, and I want a tool each mechanic can keep in a pocket: clip it to the end of the dead wire and to the chassis, press a button, and read how far away the break is.

A wire in a loom has roughly 100 pF to its surroundings per metre, so its capacitance gives the length up to the break. I need 0.2 to 8 m, repeatable to 1 cm on the shorter runs, which is about 1 pF. The figure per metre changes from loom to loom, so let the mechanic enter it, calibrate on a known good wire, or measure from both ends and have the tool work out the break from the ratio and the total length.

The awkward part is the metre of test lead. As ordinary cable it adds as much as the wire we are measuring, and changes when someone moves their hand. Moving the lead must not shift the reading by more than 2 cm. Looms are also damp: 100 kΩ of leakage to chassis should not be mistaken for extra length.

People will clip this to live wires. It must take 30 V of either polarity indefinitely, and 100 V spikes from a relay or injector coil, without harm. Live wires should show "LIVE" and no distance. If the wire turns out to run through to chassis or a load, say that instead of a length. The protection mustn't swamp a picofarad. Keep the test signal below 0.3 V peak, so it doesn't wake up a control module somebody forgot to unplug. Airbag wiring is off limits.

Two AAA cells, used until they are flat, with automatic switch-off; it has to survive a year in a drawer. A small display readable in a dark footwell, three buttons, no wireless. Expect -10 to 50 °C and drops onto concrete. The lead and its connector are yours to specify. Two layers and cheap parts please, because these will get lost.
