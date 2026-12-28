# Sixteen-coil pinball driver that cannot leave a coil on

A pinball coil is a heater that happens to throw a ball. Our strongest flipper winding is 4 ohm: on 48 V it draws 12 A and turns nearly 600 W into heat, which is harmless for 30 ms and a fire after a few seconds. This board goes under the playfield of a home-built machine and drives sixteen such coils. Its real job is making sure none of them ever stays on.

The coil supply is 48 V in this machine and 70 V in the next, so design for 80 V at the terminals. Weaker windings go up to a few hundred ohms, and any output may get any coil up to 12 A. Allow for three strong coils firing together, plus two flippers held up indefinitely at about 1 A each. Bumpers can fire five times a second. Logic power is a separate 12 V feed. The coils are on up to 1.5 m of ordinary hookup wire, some with their own diode and some without.

Commands arrive on a daisy-chained RS-485 pair at 1 Mbit/s, shared with other boards. Eight local switch inputs (plain contacts to ground) let flippers and bumpers react within a couple of milliseconds without waiting for the bus.

Failures I expect it to survive without cooking a coil:

- firmware hung, or bus silent
- a playfield switch stuck closed
- an output transistor failed short, which is how they normally fail; current in that coil must still stop within about 100 ms
- the ground wire between the logic and coil supplies left off

The first three must be caught in hardware. No coil may see full power for longer than about 100 ms, yet a flipper hold has to last as long as the player presses the button. An opened coin door also removes coil power, through its own switch loop.

Coils give their energy back when they turn off. Flippers must drop smartly, and the supply will not absorb what comes back. All that happens beside logic and switch wiring.

I want a light per output, and a report of which channel failed. How coils are grouped, sensed and cut off is yours. Lamps and servos are handled elsewhere.
