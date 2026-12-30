<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
## This step: find the one worst electrical fault by numbers, and cure only that

Others have looked this board over several times and finished it. What survives such passes cannot be seen in a picture; it has to be calculated.

1. **List, before you look at the layout.** From `in/circuit.md` and what you know of the parts, write down the 6 to 10 quantities on which this circuit's function depends most: errors in what it measures or regulates, dips at the supply pins, spikes and ringing in the switching loops, noise into the quiet nodes, heat and temperature errors, leakage. For each: between which pads, the limit in real units, and why that limit.
2. **Measure them all.** `bin/ask BOARD [BOARD2] KIND ..` (drop, res, loop, supply, couple; `bin/ask -h`) answers most copper questions. For what it cannot express (heat, leakage, ..) write a small model of your own; compare layouts with it rather than trust its absolute value.
3. **Is it real?** For the worst two or three: does the number describe the error the circuit really makes, with its reference point, averaging and assumptions? Is the value above the limit by more than the tool's error band? A coarse grid merges copper across narrow gaps (`--pitch`); check by a second way, a hand formula or a finer grid.
4. **Choose one, or none.** A fault is worth a change only if all of this holds:
   - it spoils what the circuit is for (a wrong measurement or regulation, a dip or spike beyond a rating, a part beyond its temperature limit), at the typical operating state, not only at the worst assumption of every value;
   - it is over its limit, or so near that your uncertainty reaches it;
   - you see a cure that takes away at least half of the part the layout causes, by more than the uncertainty between two layouts in your model.
   Errors in what the circuit measures come first: a few millimetres of shared copper often cause them, and they can be cured completely. The heat of power parts seldom gains more than a few kelvin from layout.
   If no fault meets this, say so with the numbers, copy the board unchanged and stop. That is a good result, not a failure.
5. **Where does it come from?** Which piece of copper is shared, which loop takes up the field, which path carries the heat, and how much each contributes.
6. **Cure it at the root**, with as large a change as it takes: move parts or a group, other routes, a separate track to the reference point, another way for the return, a longer way for the heat. If there is a floor below which the layout cannot go, prove it.
7. **Nothing else gets worse**: measure the whole list again and compare with the start. Beyond the list, compare by coordinates: distance of every capacitor of a switching loop (the bulk capacitor too) from its transistor and diode, area of the switching node, length of gate, level-shifter and feedback tracks and what runs beside them, loss in the main path. If one of these gets clearly worse, find another cure or take the change back.
   Marks (pin 1, polarity) and references move with their parts; new copper stays out of reach of screw heads and washers (3.5 mm from the centre of an M3 hole); vias stay out of solder pads. Rules and connections last.

End your own processes by process number, never by name.
In your reply (up to 300 words): the list with share of the limit before and after, what was real and what was not, the fault you chose, where it came from, what cured it, what got worse.
