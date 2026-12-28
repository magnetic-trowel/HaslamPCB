# Single-axis analog servo amplifier for an old CNC mill

When a brushed servo drive dies in a 1980s machining centre and there is no spare, the mill gets scrapped, though the iron is good for another thirty years. I need a replacement for one axis that takes the wires already in the cabinet and behaves like the original: velocity command in, tachogenerator feedback, motor out. Analog loops, no firmware.

The motor is a permanent-magnet DC servo: 90 V, 12 A continuous, 25 A peak, 1 to 5 mH, about 2000 rpm at full voltage. It must drive and brake in both directions. 25 A should be available for about 2 s, then fold back to the continuous rating. The limit has to hold through a stall or a shorted cable, because too much current demagnetises a motor nobody makes any more.

Supply is the machine's own transformer, rectifier and capacitor, nominally 120 V DC, 90 to 135 V in practice. There is no other supply, so make the control rails from it. When a heavy table stops from rapid, a couple of hundred joules come back in a fraction of a second. The cabinet capacitor takes perhaps a quarter of that before the bus gets to 160 V, so the board has to steer the rest into a resistor bolted to the cabinet wall.

Signals on the control side:

- Command, +/-10 V differential from the CNC, a few metres of old shielded cable, with the CNC's ground up to a couple of volts away from ours
- Tachogenerator, somewhere between 3 and 20 V per 1000 rpm depending on the machine, on the original cable, which runs beside the motor leads
- Enable from a dry contact, and a fault relay contact good for 24 V DC, 1 A, that opens on fault or lost power

Trim pots for gain, offset, tach scale and current limit, reachable from the front with the drive running. Someone's fingers will be on them with the bus live, so everything on that side needs proper insulation from the 120 V side. Lamps for power, enabled, current limit and fault.

The number that matters most is creep. With zero command and the offset trimmed, the shaft should turn at less than 0.5 rpm from a cold morning to a hot cabinet, 10 to 50 °C. On a 7 V per 1000 rpm tach that is about 3.5 mV, a few centimetres from a bridge swinging 120 V at roughly 20 kHz. Wherever you choose to cross the insulation, remember that its drift may land in that figure. I'd like the velocity loop usable to about 100 Hz.

A broken tach wire is the dangerous one: the amplifier sees no speed and applies full torque, and the motor can pass 400 rpm in 50 ms. An open, shorted or reversed tach has to disable the bridge within that time of the motor starting to run away. A shorted tach looks just like a motor at rest, so one simple threshold won't do. Power-up, power-down and a sagging bus must not twitch the axis either. The E-stop contactor and its braking resistor stay in the cabinet, external to this board.

It mounts on a flat heatsink plate in a closed, oily cabinet, power terminals at one end and signals at the other, within 220 x 140 mm. No fan. Terminals should take 2.5 mm² wire. I don't mind big through-hole transistors; I'd prefer ones the next person can replace.
