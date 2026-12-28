# A kilobit of real core memory for my Z80 trainer

You've done far more analogue work than I have, so I hope you'll take this on. I teach an evening class on old computers. We have a Z80 trainer on the bench, and I have a jar of surplus 1 mm ferrite memory cores. I want the class to thread a 32 x 32 plane by hand and then watch the Z80 store a program in it, pull the plug, plug it back in and run the program.

So the board is a frame with electronics around it. In the middle there's a clear area for the cores, roughly 75 mm square, with threading pads on all four sides: 32 X lines, 32 Y lines, and one sense wire that snakes through all 1024 cores. People will be soldering hair-thin enamelled wire there with tweezers, so leave room for hands and keep tall parts away from the opening.

What I know about the cores, from a test rig with a few of them:

- At room temperature they flip reliably with about 300 mA in each of the X and Y wires. Anywhere from 250 to 340 mA works, and 300 mA in one wire alone doesn't disturb them.
- The current reverses: one direction reads, the other writes.
- A flipping core gives around 35 mV on the sense wire, either polarity, lasting a bit over half a microsecond. The useful moment is 0.5 to 1.2 µs after the drive edge.
- Warm cores need less current. My hair-dryer test says very roughly half a percent per degree. The classroom runs from 10 to 35 °C, which uses up much of the margin, so the drive should follow the plane's temperature. Let me trim both the current and the slope.

What frightens me is the sense side. Every read also nudges 62 other cores that share the two selected lines, and the drive edges throw spikes into the sense wire far bigger than the signal. The threading pattern cancels only part of that. I need to be able to move the sampling moment and the threshold, and to see the drive current, the sense signal and the strobe on a scope without soldering anything. Plotting where it stops working is one of the lessons.

To the Z80 it should look like 128 bytes of ordinary memory at an address I can set with switches. The trainer runs at 4 MHz with a 5 V TTL-level bus on a 40-way ribbon about 150 mm long, wired pin for pin like the Z80 chip, WAIT included. Reading eight bits in turn is fine, and so is holding the processor for 50 µs per byte. Reading wipes a core, so the board has to write the value back by itself before it lets go.

Two things would ruin the demonstration: a stray drive pulse as power comes or goes, and losing power halfway through a read, before the bit is restored. Neither may corrupt the contents. Also, a crashed sequencer must not leave current flowing through my students' wires.

Take power from a 12 V, 2 A wall adapter. The trainer can't spare any 5 V, and either one may be switched on first.

How you do the sequencing is open. The one rule is that the data has to come from the cores, with no other memory secretly holding it. Driver circuit, sense amplifier and board size are yours too.
