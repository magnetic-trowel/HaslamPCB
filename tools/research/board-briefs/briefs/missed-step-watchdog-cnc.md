# Missed-step watchdog for one CNC axis

Last month the Y motor on a customer's router stalled on a clamp. The controller never knew, carried on from the wrong place and drove a cutter through the vacuum bed. Open-loop steppers do that: the controller counts the steps it sent, not the ones that happened.

I want a small box that watches one axis and pulls the plug. A machine that needs more gets more boxes.

**What it reads.** Step and direction, tapped off the terminals between controller and drive. These are 5 V signals, up to 80,000 steps a second, pulses as short as 3 µs. On the screw goes a 1000-line quadrature encoder, 5 V, 60 mA, differential outputs, on up to 5 m of cable beside the motor lead. The screw tops out at 1500 rpm.

**What it does.** If the screw is further from its commanded position than the limit I set, a relay contact opens within 10 ms. It stays open, with a red light on, until someone presses reset, which also starts the comparison afresh. No laptop: I want switches for the drive's setting (400, 800, 1600 or 3200 steps per turn) and for the limit (a hundredth, a fortieth, a twentieth or a tenth of a turn).

**The contact.** It sits in the machine's 24 V stop loop, up to 1 A. It must also open if the box loses power or its program hangs. An unplugged encoder or a broken encoder wire must trip it too, at the latest when the axis next moves. This is in addition to the proper emergency stop, not instead of it.

**Don't disturb the machine.** The drive inputs are optocouplers fed directly by the controller. The tap must be too light to notice, even when the box is switched off.

Power is the cabinet's 24 V, shared with contactor coils; the controller's ground is tied to the same 0 V. It needs DIN-rail mounting and pluggable screw terminals, and the cabinet reaches 50 °C.
