# Drive for our three-phase switched reluctance motors

The motor benches at our technical college, and a couple of irrigation pumps I tend in the holidays, use the same sort of machine. They are switched reluctance motors: plain steel rotor, no magnets, nothing to demagnetise or corrode, and a winding that shrugs off abuse. The motors have been faultless. The drive has not. It was put together from two ordinary three-phase inverter modules by someone who has since left, and it has eaten its bus capacitors twice, dies if a motor lead falls off, and gives students nothing to look at. I want a proper single board to replace it.

An ordinary three-phase driver can't do this job. The three windings are separate, so there are six motor wires, and each one gets its own current pulse in one direction only, timed to the rotor. When a pulse ends the current has to be forced to zero quickly by putting the full supply across the winding backwards, or it hangs on past alignment and brakes the motor. All that stored energy goes back into the supply, every stroke, on every phase.

**The machines.** Three phases, 12 stator and 8 rotor poles, up to 3000 rpm. Winding inductance runs from about 0.4 mH with the poles apart to 3 mH with them lined up, and the steel saturates before full current. Peak phase current is 15 A, regulated by chopping; two phases overlap briefly at changeover. Winding resistance is about 0.25 ohm. Shaft power tops out around 200 W. The motor cable is up to 3 m, on terminals that take 2.5 mm² wire.

**The supply.** Nominal 48 V. On the bench it is a 10 A mains power supply that cannot absorb anything coming back. At the pumps it is four lead-acid batteries, so 42 to 58 V, connected live by hand through 2 m of cable. In either case the bus must never rise above 75 V, including when a student brakes a flywheel or the supply trips out at full speed. Don't assume the battery is there to take the energy. Your bus capacitors will take the difference between pulses going out and pulses coming back, for hours, and that is what cooked the last set.

**Control.** I want an STM32G4, because our teaching code already runs on that family. It needs to command every power switch independently, since comparing hard and soft chopping is one of the lab exercises, and measure all three phase currents at once. Position comes from either three open-collector optical sensors on the motor (5 V supply from the board, 50 mA total) or a 1024-line incremental encoder with 5 V differential outputs. We also need a speed knob, a run/stop switch, a CAN port for the pump controller, and USB for the laptop.

**What the students see.** Three BNC outputs showing phase current at 100 mV/A, clean from DC to 50 kHz and within 2 % after calibration, live even while the processor is stopped at a breakpoint. The same for winding voltage would let them work out flux linkage, scaled to suit a scope, and I'd take that on test posts if BNCs won't fit. Bear in mind that the scope is earthed and the laptop often is too. Neither one's ground lead should end up as a return path for motor current.

**Abuse it has to survive:**
- a motor lead pulled off or shorted to its neighbour while running
- code halted mid-stroke, or both switches of a phase left on: a hardware current limit around 22 A has to act without the processor
- the rotor locked with one phase held at 15 A for 30 seconds, which is a normal alignment exercise
- full current demanded on the very first pulse after the drive has sat idle, and a switch then left on for a whole stroke

The locked-rotor case deserves some thought about heat. At standstill the chopping duty is tiny, so nearly all the current is circulating through one freewheel path rather than being shared out over three phases. Our old board has a brown patch there.

Everything bolts to the aluminium back plate of a ventilated steel box, at up to 40 °C. No fan if you can manage it, and the plate may be used as the heatsink. Room for the board is 200 x 140 mm, with 45 mm of height above it. Power and motor terminals go along the bottom edge; BNCs and USB have to come out at the front, on the opposite side.

I also want a light per phase and one for a fault, big enough to see from the second row, and a clear warning when the bus is still charged.

How you build the power stages, drive the switches, sense current and deal with the returned energy is up to you. A braking resistor can sit off the board on a pair of terminals. Leave out sensorless operation and mains input.
