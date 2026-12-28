# New sensor board for NES light guns

The sensor chip inside NES light guns is long gone, and dead guns are piling up here. I'd like a drop-in board. No microcontroller, please.

**What it sees**

The photodiode sits behind the gun's lens, 1 to 3 m from a CRT TV. Each scan line gives a flash a few microseconds long, repeating at 15.7 kHz, tens of nanoamps by my estimate. A lamp can give a hundred times that, steady or flickering at 100/120 Hz, and must neither trigger the output nor blind the sensor.

**What the console expects**

The light line is held low while dark and let go when the beam is seen; the console pulls it up to 5 V. On a white target it should stay released for at least 20 scan lines (64 µs each). It should respond within a few lines and be low again within 15 lines of the light stopping, or games assume cheating.

**Wiring**

Power is the console's 5 V, under 10 mA. The lead is about 3 m, unshielded, with ground, light and trigger. The trigger switch lands here too, pulling its line low; keep the original's 10 µF across it.

**What killed my prototype**

A TV's deflection radiates at exactly our frequency, and the 5 V carries it too. My output switching also fed back and it chattered.

**Fit**

25 x 40 mm, 10 mm tall, diode facing forward at one short end, wires at the other.
