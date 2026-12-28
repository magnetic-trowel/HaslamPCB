# 8-bit processor from 74-series logic, for a teaching lab that can't afford downtime

On a typical morning in our computer architecture lab, three of the sixteen wire-wrapped processors are down and an assistant is hunting loose wires while students wait. Every spring about sixty students spend five weeks on these machines, because they can see them working. I want one printed board that replaces them, that I can reorder, and that my staff can repair at a bench.

**What the machine is**

A complete microcoded 8-bit computer in standard logic chips. No microprocessor, FPGA, CPLD or microcontroller anywhere, because the point is that nothing is hidden. It needs:

- an 8-bit data path with a handful of registers, a 16-bit program counter and address path, a stack pointer and flags
- an ALU doing add, subtract, AND, OR, XOR and shift
- a microcode sequencer with conditional branches, with the control store in flash
- 32 KB or more of fast static RAM, plus a flash for boot code
- a serial port at 115200 baud, on a 6-pin header for the usual 5 V USB-serial cable; a bought UART chip is acceptable here

The instruction set and microcode are ours to write, but we need the hardware's control word and timing documented well enough to do it. I'd guess 100 to 140 logic packages. The old 74181 ALU chip is close to unobtainable, so don't build around it.

**Speed**

Three clock sources: a debounced single-step button, a slow adjustable clock of about 1 to 100 Hz, and a 10 MHz crystal. Changing between them while running must never produce a short pulse. Ten megahertz has to be solid, on every board of a batch, at any supply from 4.75 to 5.25 V and any room from 15 to 35 °C. A machine that crashes once an hour is worse than a dead one, because students blame their own microcode.

That leaves 100 ns per cycle. Flash of the ordinary parallel sort takes 55 to 70 ns before anything else has happened, so how the control store keeps up is a real decision, and it is yours. I'd like to see a worst-case timing budget, using maximum delays rather than typical ones.

**Seeing inside**

Every bus, register, flag and control line gets an LED, about 200 in all, grouped and labelled so that a student three feet away can follow an instruction. Around 2 mA each is bright enough. The lights must not slow or load the buses. Each bus also needs a 0.1 inch header that our logic analysers can clip to, with enough ground pins to give an honest picture, and so do the clock and a trigger.

**Where the old ones fail**

It has never been 10 MHz as such that hurts us; it is the edges. Fast CMOS logic switches in 2 or 3 ns, and when a 16-bit address and 8 data lines change together, something like 2 A is demanded for that instant. The ground inside the chips jumps and a quiet output blips. If that blip lands on a clock or a memory write line, a register changes that shouldn't have.

Clock arrival is the other one. The flip-flops we use can change their outputs in as little as 1.5 to 2 ns and need their inputs held for 1 ns. If one end of a large board sees the clock a nanosecond or so late, data slips through a register early, and no amount of slowing the clock cures it. The third is two drivers on one bus for a few nanoseconds whenever the microcode changes. We have cooked buffers that way.

I don't insist on one logic family. Use fast parts where the timing needs them and slower ones where it doesn't.

**Power**

A 5 V, 4 A plug-in supply on a barrel jack. I expect 1 to 2 A, of which the lights are up to 0.4 A and change with the data. Students will plug in the wrong adapter: 12 V or reversed polarity must not destroy the board. Reset has to be clean when power is applied slowly or dips.

**Repair and handling**

- Logic chips with visible leads, 0.65 mm pitch or coarser. No parts with hidden pads.
- Both flashes must be reprogrammable without a soldering iron. Sockets are fine.
- Ordinary logic from more than one maker wherever possible. I'm planning on ten years of spares.
- The layout on the board should resemble the block diagram in our textbook: sequencer, registers, ALU and memory as recognisable areas, with their names printed. I accept that this fights with the wiring; where it costs you the 10 MHz, speed wins.

It stands on rubber feet on a bench, parts exposed. Our storage shelves take 300 x 250 mm. Four layers is what I've budgeted for; tell me if you need more and why. Power, reset, step and speed controls belong along the front edge, and cables leave from the back.
