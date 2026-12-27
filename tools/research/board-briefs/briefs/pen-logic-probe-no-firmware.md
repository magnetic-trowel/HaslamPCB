# Logic probe for the electronics classroom

Our classroom logic probes lie: they show "low" when touching a pin connected to nothing. My sixteen-year-olds need honest ones, with no microcontroller, because we'll study the schematic.

It clips onto the supply of the circuit being tested, 3 to 15 V, taking under 25 mA. Clips go on backwards every week; that must do no harm. The tip must survive 24 V and -15 V.

Lamps: high, low, pulse. A switch chooses TTL thresholds (0.8 and 2.0 V, on 5 V circuits) or CMOS (30 % and 70 % of the supply). Between the thresholds, or on an open pin, high and low both stay dark. A pin held up by 100 kΩ must still read high. The pulse lamp flashes for about a tenth of a second whenever the signal crosses between valid levels, even for a single 10 ns pulse from 3.3 V or 5 V logic.

The tip must barely load the circuit, 15 pF at most, yet an open one must settle in the undecided zone at any supply voltage. Nor may the pulse lamp flash because another lamp switched or half a metre of ground lead rang.

The board slides into a clear plastic tube slotted for the switch: at most 16 mm wide, 120 mm long and 5 mm of parts on either face, tip and supply leads at opposite ends.
