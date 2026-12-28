# A 256-speaker ultrasound tile for the school science club

My club (ages 14 to 18) wants to float polystyrene beads in mid-air and draw shapes you can feel on your palm. Both need a flat array of 40 kHz transducers, each with its own phase. I'd like one tile we can build this year, and three more later that sit against it and act as a single array.

The front is 16 x 16 open-type transducers, 10 mm size (Murata MA40S4S or equivalent), on a 10.5 mm grid. The club will solder those by hand; everything else should arrive assembled on the back. All four edges must allow another tile to butt up with the grid unbroken across the seam, so the board can't exceed 168 x 168 mm and nothing may overhang. Teenagers must reach all 512 pins with an iron.

Each element is about 2.5 nF, give or take 20 %, and gets a 40 kHz square wave. I want the drive voltage adjustable from about 5 to 18 V for the whole tile, with phase in steps of 1/32 of a cycle and a separate strength for every element. When a focus happens to line up all 256 edges, the drivers want roughly 12 microcoulombs at once, just when a sagging rail hurts most.

A PC works out the patterns and sends them over USB, 1,000 complete updates a second, each applied to all elements together; skin only feels a focus that flutters at up to 200 Hz. Any FPGA with free tools will do. Tiles need a cable link that keeps them on one clock and within 0.2 µs of each other.

Power is a 24 V, 2.5 A brick per tile. At full drive I expect 30 to 40 W, about 10 W of it in the electronics rather than the transducers. The back may have a quiet fan, but the tile often lies face up on a table for an hour.

Some transducers will go in backwards. Give us a way to find them and store corrections on the tile.

This is loud even though nobody hears it. Outputs must stay silent at power-up, before the FPGA is configured, and within 100 ms of the PC going quiet. Add a hardware off switch.
