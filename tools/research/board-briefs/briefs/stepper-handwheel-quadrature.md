# Stepper motor as a handwheel, with quadrature out

A scrap NEMA 17 stepper makes a fine jog wheel: 200 crisp detents per turn, and free. I want a small through-hole kit board that turns its two winding voltages into 5 V A/B quadrature, 200 counts per turn, for a hobby CNC controller's encoder input. No microcontroller.

The motor is a generator, so amplitude follows speed. At 5 rpm a typical one gives about 80 mV peak, at about 4 Hz. A hard flick to 10 turns a second gives 10 to 30 V at 500 Hz, depending on the motor. The same inputs must read the first without chattering on hum and survive the second without their switching point moving. Don't load the windings so heavily that the wheel feels braked.

The awkward part is reversal. Both voltages collapse to zero as the wheel stops, then both change sign as it backs up. Being a count or two out there is acceptable; a burst of false counts is not, nor is any output movement while the wheel sits still.

Work from 5 rpm upward. Slower may miss counts, and the instructions will say so.

Power is 5 V from the controller, 10 mA at most. Outputs drive 1 m of unshielded cable. The board mounts behind the motor within its 42 mm square, with screw terminals for the four motor wires. Two layers, common parts, solderable by a beginner.
