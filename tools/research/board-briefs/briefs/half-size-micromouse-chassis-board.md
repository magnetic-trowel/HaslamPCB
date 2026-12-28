# Half-size maze mouse, circuit board as the frame

Half-size contest mazes have 90 mm squares and walls 25 mm high. This mouse has no chassis, only the board. I make the wheels, gears and mounts to suit your layout.

Finished mouse under 20 g, so the board with its soldered parts gets 5 g. No wider than 38 mm, because it cuts corners diagonally between posts, and about 55 mm long. Leave slots for a wheel each side and a fan opening, about 20 mm.

What it carries:

- two 6 mm coreless drive motors, forward and reverse, about 1 A each when stalled
- one suction fan motor, one direction, 0.7 A steady
- one lithium cell, 3.7 V, 120 mAh, on a small plug
- a magnet in each wheel hub, read for speed and distance
- a turn-rate gyro
- four infrared lamp-and-eye pairs, two ahead, two at 45 degrees
- an STM32, because my code is for it
- a button, a few lights, a way to load programs

The eyes must give a full set of wall readings 1000 times a second. At 3 m/s that is one every 3 mm. The lamps flash hard and briefly, and room light has to be subtracted.

My last mouse saw phantom walls whenever the fan ran. Launched on a half-flat cell, it rebooted. The cell can dip to 3.0 V. Never again.

I charge the cell off the mouse.
