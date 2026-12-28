# Ring-shaped electronics for a school field mill that warns of charged cloud

Our school shares a hilltop playing field with a radio club, and we'd like to clear the grass before the first lightning, not after it. An electric field mill can do that. Commercial ones cost more than our yearly equipment budget, so the metalwork group has built the mechanics and I need the board.

A shutter with four openings turns in front of two sets of fixed steel plates. As one set is covered, the other is exposed. Each set has 50 cm² of area. In a field of 100 V/m that is about 4.4 pC, so the plate current is a nanoamp or so. Fair weather is around 100 V/m. Under a storm we expect thousands, of either sign, and the sign matters to us. I want to read from -20 to +20 kV/m without anybody switching ranges, and see a change of 20 V/m. We will calibrate the scale ourselves against a parallel plate, so 5 % gain stability is enough. The zero matters more: it should stay within 50 V/m from -10 to 45 °C. Ten readings a second, because a nearby flash shows as a sudden step.

The motor goes through the middle of the board. It's a small three-phase brushless type, 28 mm across, with bare windings and no sensors in it, 12 V, about 150 mA running and 1 A when starting. The board drives it and holds its speed. You may choose anything from 1,000 to 1,800 rpm, but there are mains cables under the field, so choose with that in mind. The board also has to know where the shutter is. The shutter itself is earthed only through a carbon brush on the end of the shaft, and that brush lands on your board.

So the board is a ring: 110 mm outside, with a 32 mm hole. The plates, slightly overhanging it, stand on four insulated posts, screwed to it where you like, about 10 mm in front, and one short wire from each set comes to the board. What the motor radiates is locked to the same rotation as the signal, so averaging won't remove it. A pupil's breadboard showed a steady "field" with a metal lid over the plates. With that lid on, I want to see zero whether the motor is pulling hard or coasting along.

The mill hangs face down on a 3 m mast. Rain won't fall into it, but fog, spiders and salt will get in, and the plate insulators will be damp at times. The plates also have to survive a strike a few hundred metres off and a child's static shock. Protection that leaks a little when warm would show up as weather.

A 60 m four-core cable goes to the clubhouse. It brings 24 V DC, which may be anywhere from 18 to 28 V at the mast, and carries the readings back over RS-485 at any modest speed. A strike nearby can lift the mast by kilovolts compared with the clubhouse. I accept losing a mill that way, but not the clubhouse computer or its user. Direct hits are out of scope.

If the shutter stalls or the input saturates, the reading must be marked invalid. A dead mill reporting calm sky is the worst outcome.

Any processor will do if pupils can reprogram it with free tools. The clubhouse display and siren are a separate project.
