# Replacement drive for five-phase stepper motors

Five-phase steppers outlive their drivers. The surplus linear stages and rotary table on my shelf came out of semiconductor gear and are beautiful, all with 0.72 degree five-phase motors. The matching drivers are dead, discontinued or priced like jewellery, and an ordinary two-phase stepper chip can't run them. I'd like one board that runs them all.

The motors have five leads, with the windings joined in a ring inside (the "new pentagon" arrangement), rated 0.75 A to 1.4 A per phase. Every lead feeds two windings, so a lead carries up to about twice the phase current: plan on 2.8 A peak in and out of each one, and on holding that at standstill for hours. Motor cable is up to 3 m.

Supply is 24 to 36 V DC from a bench or DIN-rail unit good for 5 A. A loaded stage stopping quickly will push energy back into it.

Control is step, direction and enable from a motion controller, 5 V, single-ended or differential, up to 250 kHz. These inputs should be isolated from motor power. I also want an isolated fault output, a way to set running and holding current, and a choice of resolution from 500 to 10,000 steps per turn. Pick whatever microcontroller suits.

Smoothness is the whole reason to keep these motors. The step pattern repeats every ten full steps, so if one lead's current reads a few per cent off from the others, the stage gets a wobble at that period and I can see it under the microscope. I'd like the five currents matched within 2 % from about 10 % of full current upwards, and no audible whine when holding. The awkward part is getting readings that good beside five nodes switching the full supply, at every motor position, moving or parked.

It must survive a shorted or unplugged motor lead, and shut down rather than cook. It will sit in a closed box at 40 C with no fan; the box wall can take heat. Put motor and supply terminals on one edge and control on the opposite one. Keep it under 100 x 80 mm, the space the old drives left.

No encoder input, and no support for ten-lead motors.
