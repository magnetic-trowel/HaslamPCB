# 80 mm LED tile, 32 x 32 pixels at 2.5 mm, for a curved wall

Bought LED panels are 160 mm or wider, and on a tight curve they look like a polygon. Our student sculpture project is a convex video wall, 8 tiles wide and 3 high, for a gallery show that opens in ten weeks, so we need our own tile: 80 x 80 mm, 32 x 32 RGB pixels on a 2.5 mm pitch, everything else on the back. We will order 26 boards, fully assembled on both sides, after a first batch of two.

**What it has to look like**

The tiles sit edge to edge with no frame. The 2.5 mm spacing has to carry on across the join, so the outer LEDs are centred a nominal 1.25 mm from the board edge on all four sides. From 2 m away a dark or bright line is far more obvious than a dead pixel. The board must never be larger than 80.0 mm; slightly under is fine. Please think about how the boards come out of the production panel: a break-off stub shows as a gap, and there are LEDs right at every edge.

The front carries only the LEDs. Black or dark-faced ones are preferred. Whatever you choose, there must be at least 30,000 of a single type in stock at the assembler, enough for both batches. Brightness steps between tiles are our second fear: we can calibrate small differences in the controller, but not a tile that is dimmer in one corner than the other, or that changes when its neighbour lights up.

**Signals**

Our controller is a Colorlight 5A-75B receiving card with 16-pin HUB75 outputs. The tile takes HUB75 in and passes HUB75 out, on 2 x 8 pin, 2.54 mm shrouded headers with the usual pinout. It should behave as a standard 1/16-scan 32 x 32 panel with plain shift-register style drivers that need no special start-up commands, so the card's built-in settings work: two sets of RGB data, four address lines, clock, latch and output enable.

We chain eight tiles across on ribbon cables of 150 mm or less, and want a 20 MHz clock at the last one. The card may send 3.3 V or 5 V logic levels, so accept both. Clock, latch, blanking and address pass through every tile, and any difference in delay between them accumulates eight times over.

**Power**

Each tile gets 5 V from a shared supply through its own two-wire lead of up to 1.5 m, so expect 4.6 to 5.2 V at the connector. Someone in a hurry will plug it in live, and someone will reverse the polarity. Do not feed one tile through another, and do not count on the ribbon cable for return current.

We want about 1000 cd/m² at full white and will budget 1 A average per tile, 24 A for the wall. In a 1/16 scan only two rows are lit at a time, so all of that amp goes through two row switches, and moves to the next pair every ten to fifteen microseconds. Our breadboard tests showed a faint copy of each bright row on the row after it, visible in dark scenes. A single white pixel on a black background must not have a visible twin, at any brightness setting.

**Mechanics and heat**

The wall radius is 1.5 m, bending in the horizontal direction only. Tiles stay flat and meet at about 3 degrees, which means their backs lean towards each other. Nothing on the back may overhang the edge, and anything tall should stay away from the left and right sides. Total height behind the board is limited to 18 mm with the ribbon connectors mated.

Each tile is held by four M3 fixings on the back, in from the corners. No screw heads or holes can appear on the front.

Flatness matters because the lights graze the surface: more than about 0.3 mm of bow across a tile, once it is fixed to the frame, will show.

The frame is open at the back, with still air at up to 30 °C. At full white that is 5 W in a tile smaller than a hand. No part of the front should pass 75 °C.

**Money and what is up to you**

We have about 60 euros per tile, assembled, for the 26. Four layers is what we have pictured, and six is acceptable if you can show us why four does not work. Standard drilled vias only; we cannot pay for filled or laser-drilled ones.

The LED, the drivers, how rows are switched, how the current is set, and the orientation of everything on the back are yours. Several of the usual row-driver chips are out of stock at the assembler, so ordinary transistors and logic are fine. A processor, colour calibration storage and the frame are not part of this job.

One request for bring-up: with no controller connected, a powered tile should stay completely dark.
