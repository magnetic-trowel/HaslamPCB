# Household background radiation monitor that runs ten years on one cell

This is a gamma and beta background counter that hangs on a wall or rides in a coat pocket, always counting, and is never opened for a battery. Portable Geiger counters usually need new cells within a year, so they sit in a drawer switched off. I want one that is still correct a decade after it is closed up.

The detector is an SBM-20 or the interchangeable STS-5, a surplus metal tube 108 mm long. It is happiest near 400 V, and I want it held between 380 and 430 V. Its anode resistor is about 5 megohms. Household background gives roughly 20 counts a minute, each taking a few nanocoulombs from the high-voltage reservoir. The supply must also keep up at 200 microsieverts per hour, close to 600 counts per second. If the voltage sagged there the display would read low exactly when it matters.

Power is one 3 V lithium manganese dioxide primary cell, half-AA size, about 950 mAh, with solder tabs. After self-discharge and end-of-life losses I count on 600 mAh, so the whole instrument has to average 5 uA or less at background with the clicker off. The cell dislikes current bursts beyond a few tens of milliamps, more so when cold, and must not be drawn down in gulps by the converter.

A 1 gigohm divider across 400 V burns 160 uW, over 50 uA from the cell even with a perfect converter, so continuous resistive sensing of the output is out. How you know the tube voltage without loading it, and when to top it up, is the main thing I am asking you to solve. Leakage matters as much: one nanoamp at 400 V is already a noticeable share of the budget, and leakage through diodes, reservoir capacitor, board surface and flux residue all counts. It also rises with humidity.

The count pulse comes from the same few centimetres of board as the converter's switching node. Converter activity must never register as a count, and no real count should be lost for longer than the top-up itself.

The microcontroller is your choice. It drives a small bare 3 V segment LCD, four digits plus a few symbols, which is always on. It shows dose rate averaged over ten minutes, with a faster response when the rate jumps, and accumulated dose. Two buttons select the view and mute a small piezo clicker. A low battery, a failed tube or lost high voltage must show as a fault, not as a reassuring low number. Provide pads for programming and for reading the log, used only on the bench.

The board and tube share a plastic case about 135 x 34 x 20 mm inside, with the tube along one long side in clips. Expect 0 to 40 C and ordinary bathroom humidity. The reservoir holds only millijoules, but nobody changing a tube should get a surprise, so give it a deliberate way to be discharged. A transformer you can buy is preferred over one I must wind. Alpha detection and radon concentration are out of scope; this tube cannot see them.
