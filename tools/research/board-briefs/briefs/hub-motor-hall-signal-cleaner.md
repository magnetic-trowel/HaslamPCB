# In-line hall signal cleaner for hub motors

Put two 36 V hoverboard hub motors on one barrow or floor cart and they upset each other: one motor pulls hard and the controller for the other one trips out with "illegal hall state". The hall wires run beside the motor wires, and the hash from one motor gets through the frame into the other one's sensors. People solder 22 nF capacitors across the lines, which often cures it, not always, and too heavy a filter upsets the motor timing.

I want a little board that goes in the hall cable, one per motor, at the controller end.

**Motor side.** Five wires: 5 V, ground and three hall signals, up to 2 m long, unshielded. The sensors only pull the line down, and weakly, so the board has to supply the pull-up. Between them they want up to 30 mA. Their ground wire jumps about when the motor is working.

**Controller side.** The same five wires, 20 cm. The board lives off the controller's 5 V sensor supply and shouldn't take more than 15 mA itself. Some controllers want 5 V signals and some want 3.3 V, so let me choose with a solder blob. Many have their own pull-ups to 5 V. The outputs should drive firmly both ways.

**The job**

- Ignore a full-size spike lasting up to 3 microseconds, up or down.
- Delay a real change by no more than 20 microseconds, and rising and falling within 5 of each other. Top speed is 1000 rpm on a 15 pole-pair motor.
- Red light when the three signals are all high or all low, including with the motor unplugged. A single bad sensor only shows for under a millisecond at speed, so stretch it enough to see. Green light for power.

These cables get chafed. If a hall signal wire touches the 42 V of a full battery, I can live with a dead board but not a dead controller.

No programming. Thumb-sized, 20 mm wide at most so it fits under heat-shrink, usual 5-pin 2.5 mm white plugs at each end, and it has to put up with vibration and 0 to 60 °C. Two layers, and cheap: I'll buy fifty.
