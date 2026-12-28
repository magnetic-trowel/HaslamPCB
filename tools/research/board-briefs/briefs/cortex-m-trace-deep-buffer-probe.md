# Trace probe with a few seconds of memory for Cortex-M

A motor controller of mine locks up about once a day, and by the time I halt it the evidence is gone. The chip can spit out every instruction it runs through its parallel trace port. I want a small box that keeps the last few seconds of that and freezes when something goes wrong.

It plugs into the standard 20-pin 1.27 mm Cortex debug and trace header through a ribbon of 15 cm or so. That carries four trace data lines and a clock, plus normal SWD, which the box also has to handle because trace gets switched on through the debugger. Targets run at 1.8 to 3.3 V, and the header has a pin that tells you which.

The fast case is a 150 MHz trace clock with data on both edges. That's 1.2 Gbit/s in total, and each bit lasts only 3.3 ns. Every board I own has its own mismatch between the lines, so sampling has to be adjustable line by line, finely enough to find the middle of each bit. And the clock isn't mine. It changes speed or stops whenever my firmware changes the CPU clock, and capture must pick up again straight away.

I want at least three seconds at full rate, recording round and round until a trigger from the PC or a 3.3 V input on a small side connector, then keeping a chosen amount from before and after. Nothing may be dropped on the way into memory.

Getting it to the PC can be slow. USB 2.0 high speed is fine, and I'll happily wait 20 seconds. I don't need live streaming at full rate.

Power comes from the same USB-C socket, 5 V, and must stay under 2.5 W so any computer port will do. It must not power the target or leak current into it when the target is off, and it shouldn't load those trace lines much, since some chips drive them weakly.

I'd prefer a Lattice ECP5, because I can use the open tools. Memory, input buffering and the rest are yours to choose. I'll write the gateware.
