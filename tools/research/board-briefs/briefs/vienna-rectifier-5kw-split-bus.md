# 5 kW three-phase rectifier with a clean input current

The plain diode bridge in the last machine tool I rebuilt distorted the workshop's supply badly. The next one gets a servo drive fed from a DC bus. I need 400 V three-phase turned into a regulated 700 V bus while drawing sine-wave current in step with the voltage.

Mains is three wires plus earth, no neutral, 360 to 440 V line to line, 50 Hz. There are welders on the same feeder, so expect surges. Full output is 5 kW, which is about 7.2 A per phase at 400 V and just over 8 A at the low end. Current distortion should be below 5 % from half load upward, with efficiency of 97.5 % at full load. What the board loses goes into a heatsink with one 24 V fan.

Power only ever flows toward the machine, and the drive has its own brake resistor, so I had a three-level Vienna stage in mind. The output has plus, midpoint and minus terminals. The servo drive sits across the full 700 V, but a 350 V coolant pump inverter hangs on the lower half alone and takes up to 500 W, sometimes while the drive idles. Neither half may go above 400 V, even when either load trips off suddenly. The midpoint is not earth; it moves with every switching edge.

Two things killed earlier attempts:

- **Lost phase.** A fuse blows and the rectifier carries on. I want it to drop to about 2 kW and report, or stop cleanly if the bus cannot be held.
- **Start-up.** The drive adds 470 µF of its own across the bus, the pump inverter 100 µF across its half. Charge everything gently, then close a relay contact to tell the drive it may run.

Control runs from my 24 V cabinet supply and must be isolated from the power side: an enable input, a fault contact and RS-485 for voltages, currents and temperature. Current readings are small signals next to 700 V edges, and a false trip ruins a cut.

An EMC filter is already in the cabinet. The boost chokes can sit off the board on the back plate. The rest is up to you.
