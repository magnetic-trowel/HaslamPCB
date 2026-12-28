# Hand-crank phone charger with an even handle

**Purpose.** Emergency charger for a cupboard or a hiking hut. Turn a handle, charge a phone. Existing ones feel awful: the phone decides how hard the handle is. The phone asks for more, the arm slows, the voltage sags, the charger tries to draw still more current, and everything stops. This one must work the other way round. The arm sets the power and the phone gets what there is.

**Source.** Brushed DC gearmotor used as a generator, two wires, winding about 3 ohms. Open-circuit voltage follows handle speed:

| Handle | Open circuit |
|---|---|
| 30 rpm, slow | 4 V |
| 90 rpm, comfortable | 12 V |
| 180 rpm, showing off | 24 V |

Children will turn it backwards. That need not charge anything, but it must not break anything.

**Handle feel.** Effort rises in proportion to speed, like stirring something thick. At 90 rpm the board should take about 6 W from the motor terminals. Above roughly 10 W, stop adding load. Speed ripple from the gears and the uneven push of an arm must not turn into judder. The load must never pull the handle to a stop, at any speed. A phone being plugged in, waking up or unplugged should not be felt as a kick.

**Output.** One USB-A socket, 5 V, up to 1 A, for ordinary phones and ordinary cables. No data and no fast-charge modes. Phones must recognise it as a charger. 90 rpm should sustain about 0.9 A. At slower cranking the phone has to be persuaded to take less. How is open, but note that many phones give up on a charger that keeps switching off and on, so a port that chatters is a failure. If power really runs out, switch off once, cleanly, and return only when there is enough to stay on.

**Buffer.** Enough stored energy to carry a full 5 W load through a 2 s pause while the user changes hands. That is 10 J delivered, so somewhat more in store. No battery: the thing may sit unused for five years and must then work. From completely empty, the phone should start charging within 15 s at 90 rpm.

**Display.** Ten-segment LED bar, 1 W per segment, showing the power arriving from the crank and not the power going to the phone. Readable at arm's length indoors. It should move smoothly enough to pace yourself by, and cost little compared with what it measures.

**Open question.** When the buffer is full and the phone wants little, the surplus has to go somewhere, or the handle has to go light. Either is acceptable. A sudden change is not. Choose one and tell me why.

**Mechanical.** 80 x 50 mm at most, in a closed plastic case behind the gearbox. USB socket on one short edge, motor wires at the other end, LED bar on the top face. Nothing taller than 20 mm. The case has no vents and a hand rests on it, so outside surfaces should stay comfortable after ten minutes at full output in a 30 °C room.

Microcontroller or not is up to you. If there is one, it has to start with everything else from a dead board, and the handle must behave sensibly before it is awake.
