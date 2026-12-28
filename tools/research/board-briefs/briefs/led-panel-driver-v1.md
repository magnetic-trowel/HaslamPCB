# Constant-current strobe driver for a machine-vision light bar

We build small inspection stations: a camera looks down at parts on a conveyor and a white LED bar lights them from the side. The bars are ours, and I want a driver to match. No processor, please.

The bar has four big white emitters in series on an aluminium strip. The string needs 12 to 15 V at full current, depending on temperature and LED batch. The driver has to flash it at 4 A at full brightness, well above what the LEDs can take continuously, in 20 to 200 µs pulses, up to 100 a second. A 0 to 10 V signal from the PLC sets the current in proportion, and I need it to track from 10 to 100 %, within 3 % of full scale. The bar hangs on 1 m of two-core cable.

Power is the machine's 24 V supply, which is 21 to 27 V by the time it reaches the board through 5 m of cable, and it gets plugged in live. The same supply feeds the camera. The board must not draw more than 0.3 A from it, even while recharging, so the camera's supply doesn't dip. The box is closed and has no fan.

Steadiness matters most. Exposures are as short as 20 µs, and two pictures taken at the same setting must see the same light within 1 %. That rules out dimming by chopping the current on and off. Each pulse should rise and fall in 2 µs or less and stay flat within 5 %. The bar cable shares a tray with the camera cable, and our last driver put faint stripes in the image through the bar wires.

The PLC also gives a trigger signal: anything over 10 V, up to 30 V, is on, and under 5 V is off. The light follows it within 10 µs, repeating to 0.1 µs at both edges. If the trigger sticks on or comes too fast, the board must stop pulses at about 250 µs and duty at about 3 %, or the LEDs burn. Going back to the PLC, a fault output pulls low (30 V, 50 mA is plenty) when the string is open or shorted. The signal cable has its own common wire, joined to the supply return at the PLC, so the two can differ by up to 0.3 V at the board. That must not show up as a brightness change.

People will unplug the lit bar and plug it straight back in. That must not hurt the LEDs or the driver, nor should a chafed bar wire touching the machine frame, which is tied to the supply return.

The board slides into slots in an aluminium extrusion, 110 x 40 mm, with 2.5 mm along each long edge kept free for the slots and 15 mm of height above the board. The floor of the box is 4 mm below the board and bolts to the machine, so heat can go that way. The power and signal connectors go on one short end and the bar connector on the other, because the PLC wiring arrives on the opposite side from the bar. Pluggable screw terminals, please, with a power light and a fault light at the power end. Surroundings reach 45 °C.

The driver circuit and how you store the pulse energy are up to you. Two layers if that does the job.
