# Timer and carriage-hold board for a repairable toaster

Two-slice pop-up toaster, sold as a kit, owner-assembled, meant to be fixed rather than thrown away. Need the control board.

**Load and supply.** 230 V, 50 Hz, 207 to 253 V. Heaters 900 W, about 4 A. Pushing the lever down closes a double-pole mains switch, which feeds the elements through this board; nothing is live before that. One element has a tap giving nominally 12 V AC at up to 300 mA. No transformer. The plug can go in either way round, so treat every node as live, tap included.

**Function**
- Hold the carriage down with a 12 V DC, 80 mA electromagnet; release it when the time is up.
- Browning knob: 1 to 4 minutes, repeatable to 5 % at a given setting.
- Second batch into a hot toaster must come out like the first. Shorten the time according to chamber temperature.
- Cancel button. Loss of power also releases.
- Jammed carriage: if the lever switch is still closed 20 s after release, the board removes heater power itself and keeps it off until the lever switch opens or the toaster is unplugged.

**Problems to solve**
- Opening the heater circuit also kills the tap. A cut-off that then drops out and re-energises the heaters is not acceptable.
- If the element burns out at the tapped section, the board's supply terminals can see full mains. It may die; it must not burn or shock.
- Ambient at the board is 85 °C in use, 100 °C worst case, with radiant heat from one side. Crumbs will land on it.
- Life: 20 years at two batches a day.

**Construction.** Through-hole only, two layers at most, common parts with several makers, values printed on the board, replaceable with a basic iron. No programmed parts: a lost hex file ends the repair. Fits behind the end panel, 110 x 70 mm, 25 mm tall. Heater and mains wires on 6.3 mm push-on tabs. The knob and button are touched by users, so their shafts must be insulated from the circuit.

Timing method, cut-off device and temperature sensor are open.
