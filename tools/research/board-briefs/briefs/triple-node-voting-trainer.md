# Triple-redundant voting trainer for a dependable-systems lab

Three small computers run the same control loop, hardware votes on their outputs, and one hobby servo follows a knob. Students break things on purpose and watch the servo carry on.

**Nodes**
- Three Raspberry Pi Pico boards in sockets, each on its own crystal and its own supply. They are standard parts with ordinary pin headers, so no pins mate first.
- Any one can be pulled out or pushed back in while the other two keep control. Students may also have a USB cable plugged into a node.
- The nodes exchange timing and state so their servo pulses line up within a few microseconds.

**Faults, one set per node, on large front buttons or switches**
- Remove its supply.
- Hold it in reset.
- Tell it to lie: its firmware then outputs a wrong but valid position.
- Make it babble: the board itself puts fast garbage on that node's lines to the other two.
- Separately, force any one voter output high or low.

**Output**
- One standard servo: 50 Hz, 1-2 ms pulse, 6 V supply, up to 2.5 A when stalled.
- No single fault above, pulled node or lost adapter may change a pulse by more than 5 µs, drop one or add one.
- The voter must not itself be the weak point. Three votes still have to become one wire at the servo; how is your problem, and the interesting one.

**Power**
- Two 12 V, 2 A adapters. Either alone runs everything, and either can be unplugged or shorted at any moment.
- A stalled servo or one shorted node must not brown out the rest.

**Indicators**
- For each node: supply present, alive, outvoted. For each adapter: present.

**Beware**
- An unpowered chip holds down any live signal wired to its pins, and can half-run on what it steals. That includes the shared position knob, which all three nodes read.
- Some single points will survive, the servo among them. Mark them on the board so students can argue about them.

Everything sits on one board, flat on a bench, with nodes and fault controls visibly grouped in three lanes. Voting must be real logic that a student can probe, not a fourth processor.
