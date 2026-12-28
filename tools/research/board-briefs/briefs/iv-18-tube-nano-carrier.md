# IV-18 display tube on a Nano carrier, everything from USB

There are four IV-18 tubes in my drawer, the long Soviet fluorescent ones with eight digits in a single glass envelope. I want a carrier that turns one into a desk readout for whatever sketch I'm playing with. The Arduino Nano plugs into sockets, the tube solders straight to the board and lies along it, and one USB cable into the Nano runs the lot.

The tube has 19 wires. Two are the filament: nominally 5 V RMS, 75 to 95 mA, and anything between 4.2 and 5 V is bright enough for me. Eight are segments, shared by all digits. Nine are grids, one per digit plus one for a separate dot and minus sign at the end. Only one grid is on at a time, and the lit digit takes roughly 20 mA in total at about 25 V above the filament.

**Two faults I want to avoid.** My breadboard version fed the filament plain DC, and the digits got steadily dimmer towards one end. It also showed faint ghosts of segments that should have been dark, because "off" was not far enough below the filament. On this board all eight digits should match, and off should mean off.

**Power.** On a Nano, USB passes through a 500 mA resettable fuse and a diode before it reaches the 5 V pin, so expect about 4.5 V there. The total, Nano included, must stay under 400 mA.

**The sketch.** It shifts data out serially from the 5 V Nano and does the scanning, so please don't use up more than a handful of pins. While the Nano is being reset or reloaded the display should be dark, not stuck with one digit burning at full current.

The leads are stiff wires coming out of one end of the glass, and the seal cracks if they are bent right at it. The Nano's USB socket must stay reachable at a board edge.
