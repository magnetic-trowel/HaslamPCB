# Kicker board for a small-size league soccer robot

Our robots play with a golf ball, kicked by a solenoid plunger. This board charges a capacitor bank from the robot's battery and dumps it into one of two coils: flat kick or chip kick. Tired students will be handling it at competitions.

**Energy**
- Battery: 6S lithium polymer, 18 to 25.2 V, shared with the drive motors and radio. Draw no more than 1 A from it while charging.
- Bank: about 1000 µF at 200 V (20 J), on the board. Full charge in 3 s, repeated for a five-minute half.
- Charge voltage settable from 100 to 200 V. If control is lost it must still never pass 210 V.

**Coils**
- Each roughly 1 mH and 1.5 ohm, on 15 cm leads. Expect 90 A about a millisecond into a full kick.
- Pulse length sets ball speed: 0.5 to 6 ms, repeatable to 20 µs. Never both coils at once.
- A jammed plunger, a shorted coil or a stuck command must not kill the switch or start a fire.

**Control**
- 10 cm cable to the robot's main board, 3.3 V logic. It arms charging, picks the coil, sets strength, and reads back bank voltage and faults.
- Infrared beam across the ball slot: bare LED and phototransistor on 20 cm leads. When armed, the kick must start within 100 µs of the beam breaking.
- Last season a hard kick sometimes reset the main board or corrupted its wheel encoder counts.

**Safety**
- Bank below 30 V within 10 s of the robot being switched off, the battery pulled or the control cable coming out, without firmware and even with one failed part.
- A light that shows the bank is live even with the battery gone.
- Referees can remove a robot for exposed high voltage, so nothing at bank voltage should be touchable from the cable side.

**Fit**
- 110 x 70 mm, 40 mm tall including capacitors; it stands behind the plunger in a robot 180 mm across.
- Coil connections on one short edge, battery and control on the other.
- Robots collide, so the capacitors need holding down.

Charger, switches, control interface and any microcontroller are up to you.
