# Tea light that recharges on a tray and lights when lifted

A restaurant I advise empties about 200 coin cells a week out of LED candles. I'd like to replace them with rechargeable ones that sit on a shared tray by day and come on by themselves when a waiter picks them up. This board is the inside of one candle.

It is a 36 mm disc with one warm-white LED in the middle of the top face. A tabbed LIR2450 lithium cell (24.5 mm across, 100 mAh, 4.2 V full) lies flat against the underside. The charging coil has to share that disc with the cell, so in practice it runs around it. Everything, cell included, must fit in 9 mm of height, not counting the LED.

The tray is a separate design. It produces a 6.78 MHz magnetic field, on continuously, with no data in either direction. A candle may be put down anywhere on it, and I expect the field through the disc to vary from about 10 to 40 A/m rms depending on the spot. At the weak end the cell must still receive 12 mA. At the strong end nothing may be damaged or get uncomfortable to hold, even with the cell already full and taking nothing.

The cell is what makes this awkward. Its steel can sits inside the coil, pushes the field aside, shifts the tuning, and turns some of the field into heat in the one part that shouldn't be charged above 45 °C.

Each evening it should flicker for 12 hours at about 5 mA average LED current, 15 mA in the peaks, and look like a flame, not a blinking pattern. Brightness shouldn't sag as the cell runs down. At 3.0 V it switches off, and a flat candle forgotten in a drawer for three months must still accept a charge, so under 2 µA.

If someone switches the tray off at the wall, the candles must stay dark. Loss of the field therefore can't be the only sign of being lifted. I can fit magnets across each tray, or hear a better idea.

We need 100 at first, so cost matters: few parts, two layers if the coil allows, no hand tuning of each unit.
