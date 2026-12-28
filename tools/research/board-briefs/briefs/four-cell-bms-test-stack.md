# Four pretend lithium cells for testing a BMS

**Need:** a bench board that stands in for a 4S lithium pack while we debug battery-management firmware. Last month a bad build held a balance switch on overnight. No more real cells on the bench until the code is trusted.

**Function.** Four cell voltages in series, each set by its own knob, 2.0 to 4.4 V. Full stack 17.6 V. Turning one knob changes that cell only; the cells above it ride up or down with it but keep their own voltage.

Currents are small, but they go both ways:

- Passive balancing bleeds one cell at a time at up to 50 mA, in bursts a few times a second.
- A bench charger with a floating output, limited to 50 mA, pushes current up through the whole stack. This can happen while a cell is being bled.

Resistor dividers were tried. The voltage collapses as soon as balancing starts, and they can't absorb anything.

**Performance**

- No cell moves more than 10 mV between 50 mA out and 50 mA in, measured at the board's connector. That includes the neighbours of the cell being bled.
- Each knob can be set to about 10 mV. Half the work is creeping one cell across an over-voltage threshold.
- Stable with the BMS's input filters attached, up to 1 uF per cell.

**Power.** A 24 V, 0.5 A plug-in supply, plus or minus 5%, two-pin and double insulated, so its output floats. It has to stay that way: the BMS has its protection FETs in the negative lead and its debugger is on my laptop. Any path from this board to laptop ground would bypass the FETs, and we'd "pass" a protection test that never happened. That's why there's no USB here.

**Connections.** 5-way JST XH socket, wired like the balance lead of a normal 4S pack. Two screw terminals for pack plus and pack minus. A test point at each end of every cell for a multimeter.

**Watch for**

- Heat in one spot. Bleeding cell 1 at 2.0 V is only 0.1 W of useful output, but if that current comes straight from 24 V, more than 1 W lands in one small part. No fan, 25 °C office, and fingers on the knobs.
- Any cell shorted for minutes: no damage.
- Someone unplugs the 24 V with the charger still connected: no damage, and no cell pushed past 7 V, or we lose the BMS chip.

**Yours to decide:** how the four voltages are made and stacked, the output stage, the knobs, board size. Two layers.

**Not wanted:** readback, a display, a microcontroller, simulated internal resistance.
