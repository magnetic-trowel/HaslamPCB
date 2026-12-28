# Driver board for the back of a salvaged 28 x 16 flip-dot panel

Flip-dot panels from scrapped bus signs turn up without controllers. I want one board per panel that mounts on its back and makes it animate.

**The panel**
- 448 dots, 28 columns by 16 rows, one coil per dot, two diodes per coil already fitted.
- I strip the old column driver chip. That leaves 28 column lines and, for each row, one "set" line and one "reset" line: 60 in all.
- To set a dot, current runs from its column into the set line; to reset it, from the reset line into the column.
- 24 V for 0.5 ms flips a dot, with the current ramping to about 0.4 A. The disc takes 60 to 70 ms to finish turning.

**What I want from it**
- 15 frames a second, even when every dot changes. One dot at a time takes 224 ms.
- Only the addressed dots move. Neighbours must not twitch.
- Under 10 mA from 24 V when the picture is still.

**Connections**
- 24 V DC, 20 to 28 V, in and out, so four panels can chain from one supply over 5 m of cable. Allow 6 A through the connectors.
- RS-485 in and out on the same chain, 115200 baud or better, with an address switch and termination I can turn on.
- Two sockets that plug onto 2.54 mm headers I'll fit to the panel: 2 x 16 for rows along one long edge of the board, 2 x 14 for columns along the other. I'll match your spacing and pin order.

**Mechanical**
- 200 x 120 mm at most, nothing taller than 15 mm.

**What worries me**
- A coil held on burns out in seconds, and these panels can't be replaced. If the processor crashes, resets or is being programmed, no coil may stay energised beyond 2 ms. That has to be in hardware.
- The pulses add up to amps while the neighbours' data runs in the same cable. One panel's flipping shouldn't sag the next one's supply or corrupt its frames.

Processor, driver type and how many dots fire at once are your choice.
