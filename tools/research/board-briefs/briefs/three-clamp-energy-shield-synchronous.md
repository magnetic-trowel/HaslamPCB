# Three-clamp energy shield that samples everything at once

Remember the energy monitor on my Uno? It swore the heat pump was cheaper than it is. The Uno reads its inputs one after another, 0.1 ms apart. That is nearly 2 degrees at 50 Hz, and at a power factor of 0.5 it's almost 6 % error.

So could you draw me a shield that catches all four waveforms at the same instant, to within 5 µs? Three are clip-on current clamps, for the grid, the solar and the heat pump: the common 100 A type, 2000 turns, 3.5 mm plug, no resistor inside. The fourth is the mains voltage, through a plug-in 9 V AC adapter that also does the isolating, so no mains comes near the board. Those adapters give 10-12 V when lightly loaded.

I want real power with its sign, so export shows up, and I'd like to see a 10 W standby load on a clamp that also has to read 100 A.

It must work on both an Uno R3 and a Mega 2560. Leave the I2C pins alone (A4 and A5 on the Uno), because my display shield sits on top and uses them. Both boards run 5 V logic and power the shield.

I will plug clamps in and out while their cables are live, and the heat pump's starting surge goes well past 100 A. Neither may hurt it.
