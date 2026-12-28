# Straight track section with the linear motor in the copper, T scale

At 1:450 a model vehicle is too small for a motor or battery, and its wheels are too light and dirty to collect current. So I want the board itself to be the motor: coils printed in the PCB, magnets under the vehicle, and the electronics on the underside. It is for an exhibition layout, running eight hours a day.

**The vehicles**

They are up to 45 mm long and 7 mm wide, and slide on printed paper glued to the board. Underneath there is room for up to eight neodymium discs, 3 mm across and 2 mm thick, flush with the bottom. Tell me how many your coils need, and their spacing and pole order. Complete with magnets a vehicle weighs 1 to 1.5 g and needs 2 to 3 mN to keep sliding. I would like about twice that available, so a speck of dust does not stop it.

**The track**

- Each board is 288 mm long and up to 60 mm wide, with the magnet path straight along the centre.
- Three boards butt end to end. A vehicle must cross the joints without a jerk or a dead spot, so the coil pattern has to carry on across them.
- On each board, two vehicles must be able to move at different speeds while a third stands still. I had pictured six separately driven sections of 48 mm.
- Speed runs from 2.5 mm/s for shunting to 125 mm/s. At the slow end I should not see steps; 0.25 mm is about the limit.

The top must be completely flat, with no parts, solder or connectors. Underneath there is 12 mm of height, and the baseboard is cut away except along the two long edges, where the screws go. The magnets also pull on steel and ferrite: anything like that under the path makes a vehicle hesitate.

**What others have done, and what went wrong**

A published hobby track uses 4-turn coils, 4 mm across, on both faces of a thin two-layer board, at 0.3 to 0.4 A. It strings more than a metre of track across 12 V. My short pieces are a different load: under an ohm and about a microhenry per phase. An ordinary stepper driver on 12 V could not hold the current down.

Heat is the other worry. If the surface gets more than about 15 °C above the room with everything energised, the paper lifts, and the drive electronics count towards that too.

**Knowing where things are**

At power-up the track has to find every vehicle, to within about 2 mm; creeping a few millimetres to do so is fine. While running it should notice one that has stalled or been lifted off. Any sensor will be sitting in the coils' own field.

**Control and power**

- USB-C to a PC for programming and for simple commands: vehicle, target position, speed. Any microcontroller with a free toolchain will do.
- One USB connection serves all three boards. A cable between neighbours keeps them in step while a vehicle crosses.
- Each board has its own 12 V, 2 A supply. Reversed polarity or a shorted coil must not kill it, and if the firmware hangs the coils go off.

Coil shape, phases, copper weight, layers, thickness, sensors and drive method are yours to choose. Curves, points and layout software are not part of this.
