# Twelve-rail bring-up supply for test chips and FPGA prototypes

Every bring-up of our group's small test chips starts the same way: a trolley of bench supplies, a nest of banana leads, and an argument about which rail came up first when something let the smoke out. I want one board that replaces the trolley.

From a 12 V brick it must feed twelve rails to a plug-in prototype card:

- one core rail, 0.6 to 1.1 V programmable, 30 A, held within 1 % DC at the prototype's pads, with a load step of 10 A in a microsecond or so when the chip's clock gating lets go; the step may move it 5 % at most, back inside 1 % within 50 µs;
- four mid rails, each 1.0 to 3.6 V at 3 to 6 A (IO, memory, a transceiver supply);
- seven quiet rails, 0.5 to 5 V at up to 500 mA, of which at least two feed PLL and bandgap pins.

They are never all at full load together: total output is about 80 W, so roughly 8 A in at 12 V after conversion losses; size the input path and the brick connector for that plus the core's transient. Every rail needs an independent on/off with a programmable delay so any start and stop order can be set from a config file, and every rail needs a current reading good to a few per cent of its own range, logged continuously — half the value of the board is being able to say "the PLL rail was drawing 40 mA more than last week's die". Rails must also be margin-able by at least ±5 %.

Faults are the point. If any rail goes out of its window, or over its current limit, or fails to reach regulation within its allowed time, everything must shut down in the reverse of its start order, fast, in hardware — not after a USB round trip — and the board must afterwards be able to tell me which rail tripped first and what it read. A sequencer-monitor of the usual sort (thirteen monitored inputs, twelve sequenced, non-volatile fault and peak logs, PMBus) covers most of this; use one if you like, but check what it actually measures. The last one we tried could be several millivolts out on a 0.8 V rail, which is fine for a fault window and no good for judging a core held to 1 %, and it could margin only ten of its twelve rails.

Two numbers set the hard part. One per cent of 0.8 V is 8 mV; at 30 A that is 0.27 mΩ, which is a short length of copper. And the PLL rails may carry no more than 30 µV RMS from 10 Hz to 100 kHz — the chip designers will blame us for any jitter they cannot explain — while the core's load step, the mid-rail switchers and the input ripple all live on the same board and the same input. The core's 10 A step must not push a PLL rail over that limit, even though every output and sense pair leaves by the same edge.

Control is USB full speed to a laptop: set voltages, sequence table, margining, read telemetry and the fault log. No display. A hardware enable input and a big off button that is honoured without firmware. The board should be happy with the prototype card absent, shorted, or hot-plugged by a student.

Mechanically: a bench board, up to 200 x 160 mm, on standoffs, open air with a small fan allowed. The rails, their senses and a few housekeeping lines leave through one high pin count connector on a board edge; its pin allocation is yours to work out, as is whether the core gets a second connector beside it. Prototypes that use the full core current plug straight in. Some low-power ones sit at the end of 1.5 m of ribbon, drawing no more than 1 A on any rail, and the rails must stay stable into that. Tell me which parts run hot; nothing should need a heatsink taller than 15 mm.

Open: converter topology and switching frequencies, how many phases the core uses, how the quiet rails are made and from which intermediate rail, where the current sensing sits, the connector family. Out of scope: sinking current, any output above 5 V, and GUI software.
