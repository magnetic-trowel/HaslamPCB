# Nine-level inverter board for a power electronics lab class

Cascaded multilevel inverters are on the syllabus of our second-year power electronics lab, but the hardware in the papers runs from hundreds of volts and I can't let twenty students loose on that. I'd like one board that does the same thing at a safe voltage.

The idea is four identical H-bridge cells with their outputs in series. Each cell runs from its own 12 V lithium iron phosphate pack, 10 to 14.6 V, so each contributes plus, minus or zero and the string gives nine levels. That is about 48 V peak, 58 V with everything freshly charged. The load is a power resistor of about 11 ohms with a 10 mH inductor in series, sometimes a small transformer. I need 3 A RMS continuously on the bench without a fan, and 6 A peaks. Students will try both a slow staircase at 50 Hz and phase-shifted PWM at up to 20 kHz per cell.

They write the control code on whatever 3.3 V microcontroller board they have, so there is no processor on this one. I want a keyed ribbon header to that controller carrying the switching commands, a common enable, a fault signal back, and the measurements. The controller is usually plugged into a laptop and therefore earthed. Its 3.3 V can spare 100 mA; add a 5 V USB-C socket if the controller side needs more.

What makes this awkward is that no two packs share a negative. Each cell's whole supply jumps by a pack voltage or more every time a cell below it switches, in tens of nanoseconds. Commands have to get across without false triggering, and arrive at every cell within about 50 ns of each other, or the steps get ugly notches.

Students make mistakes, and the board has to forgive them:

- No combination of commands, including a crashed or unplugged controller, may turn on both switches in one leg. Dead time should be set in hardware, somewhere under a microsecond.
- Dropping the enable turns everything off, even mid-cycle with current flowing in the inductor. That current will go back into the packs, and a pack's own protection may have disconnected it at that moment.
- Packs get connected backwards, and one at a time, with the controller on or off. Each cell needs to survive that and have its own replaceable fuse.
- A shorted output should trip and latch off before anything is damaged.

For measurement I'd like each pack's voltage and current plus the output current, all good to 2 % and at least 10,000 samples a second per quantity. Analog or a digital bus, I don't mind. I want a BNC with an isolated, scaled-down copy of the output voltage, 100 kHz bandwidth or better. Every year someone clips an earthed scope probe onto a floating node.

Two LEDs per cell showing whether it is adding or subtracting would be nice. Pack inputs and output should be 4 mm shrouded safety sockets, packs along one side, output opposite, ribbon and BNC at one end. The board lies open on the bench under a clear cover, and I'd like the four cells to look like four cells, clearly marked with visible gaps between them, because the layout is part of the lesson. Keep it under 250 x 200 mm. Transistors, drivers, how each cell gets its gate supply and how you isolate are your choice.
