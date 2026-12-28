# NPN curve tracer shield

Half of our electronics repair apprentices have never seen a transistor's curves, and the old bench tracer has died. I want a shield for the Arduino Uno R3 that draws the family of curves on a laptop, so they can compare a good part with a cooked one from the drawer.

Small NPN transistors only, leaded types up to TO-220. PNP and MOSFETs can wait for another board. Sweep 0 to 10 V across the part at up to 50 mA, with the base current set in steps from 5 µA to 500 µA. A socket for loose parts, plus three posts for clip leads, all on top where fingers can reach.

Everything runs from the Uno's USB lead, with no second supply. So the higher voltage has to be made on the shield, and it can't be allowed to show up as fuzz on the bottom curves, where the collector current is only 100 µA or so. At the top it is 50 mA, and one plain 10-bit reading won't cover both ends. I'd like 5 % of reading from 100 µA up. Laptop USB voltage wanders too, and the curves shouldn't wander with it.

Then there's heat. 10 V at 50 mA is half a watt, enough to warm a TO-92 by 100 °C, and the curve moves while you're drawing it. Above a few milliamps, test in pulses of 300 µs or less with long rests between, and take the reading once things have settled.

They will put parts in backwards and clip the posts together. That may finish off the transistor, but it shouldn't hurt the shield, the Uno or the laptop, and the limit on current must be in the hardware, not in my sketch. Nothing should be driven while the Uno is resetting.

We write the software. Leave the reset button reachable. Two layers, and parts big enough to repair by hand.
