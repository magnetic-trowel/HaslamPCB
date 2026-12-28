# Servo board for the back of an N20 gearmotor

I build moving displays with a dozen or more N20 gearmotors, and the wiring is what kills me: two motor wires and four encoder wires each, all back to one driver box. I want a board that solders to the motor's two rear terminals and makes it a position and speed servo on a shared cable.

**Motor**
- 6 V brushed N20, 0.2 A running, 1 A stalled, with the extended rear shaft
- the usual six-pole magnet disc goes on that shaft (7.65 mm across, 2 mm thick), up to 30,000 rpm
- position is relative; I home against an end stop

**Cable**
- four wires, board to board: 6 V (5 to 7 V), ground, two signal wires at 3.3 V logic
- up to 16 boards, 15 cm apart, fed from one end
- each board gets a new target and reports position, speed and current 50 times a second
- protocol is open, but the main controller has only ordinary 3.3 V microcontroller pins

**Size**
- 12 x 18 mm at most, across the back of the motor, no taller than 6 mm behind it
- cable in and cable out must both be reachable with motors side by side

**Behaviour**
- motor current limit set over the bus, 0.6 A by default
- jammed for half a second: motor off, fault reported
- no message for 250 ms: brake and hold off until told otherwise
- motor driven but no encoder counts: treat it as a jam, never run away

Two things worry me. All 16 running is 3.2 A, and the first board carries every bit of it, with nearly 5 A when four start together. Connectors this small are often rated for 1 A. If the heavy pair has to be soldered, say so. The other is the encoder: its sensors sit a few millimetres from a sparking motor with magnets of its own and right beside the motor's switching current. A miscount never heals, so ten minutes of starts and reversals must end on the same count.

All 16 boards must be identical as assembled. How each learns its address is up to you, as are the microcontroller, sensors and driver. I need some way to load firmware.
