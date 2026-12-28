# Logic level translator that forgives a slip onto 24 V

For our teaching lab. Students connect a 1.8 V or 3.3 V microcontroller to older 5 V parts, on benches where a 24 V rail is always a jumper wire away. The little modules we buy last a fortnight. They also guess the signal direction, and guess wrong once a long lead or a pull-up is attached. We want one that is told which way to go and that survives being misused.

**Signals**
- Eight channels. Side A works at 1.8 to 3.3 V, side B at 3.3 to 5 V.
- Two groups of four, each with its own direction switch and lamps that show the direction at a glance.
- 10 MHz square waves must arrive clean enough to clock a shift register, through 30 cm jumper leads and about 50 pF of load.

**Supply**
- Each side takes its logic voltage from the circuit it is connected to, which can spare 50 mA.
- A USB-C socket gives 5 V for anything else.
- With either side unpowered, the board must not load or back-feed the other.

**Abuse**
- Any pin, including the two logic supply pins, may touch +24 V from a stiff 3 A supply and stay there for a minute.
- This can happen with the board on or off, and while the board is driving that very pin low.
- Nothing may be damaged, nothing a student handles may get hot enough to burn, and the 24 V must not come out on the other side.
- Take the wire away and it works again. No fuses to replace.

**The conflict**
A plain series resistor big enough to survive 24 V makes the edges far too slow: 1 kΩ into 50 pF already takes about 110 ns to rise, longer than a whole clock period. A protection part that only reacts well above the logic supply can also let through enough to kill a 3.3 V input before it acts.

**Form**
Pin headers for jumper wires, one side per long edge, with a ground beside every group. The protection scheme, translator parts and board size are up to you. Negative voltages and mains are out of scope.
