# Current sniffer pencil for finding the short on a dead board

You know the job: a laptop board pulls 300 mA from the bench supply when it should pull 10, there are sixty capacitors on the rail, and one is bad. Thermal cameras find the big shorts. For the small ones I want to follow the current, by holding a pencil over a trace and seeing how much is flowing underneath and which way. At each fork, go where the current goes. No cutting, no scraping.

This is a one-handed battery tool. I don't need an ammeter: the width of the copper and my height above it change the reading, and I'm fine with a relative number and an arrow. I do need it to tell 50 mA from nothing with confidence, to show changes of about 20 mA while I hold it still, and to stay on scale at 3 A.

I tried TI's DRV425 fluxgate chip on a breakout and it sees these currents nicely, so I know it can be done. Use it or something that does as well; how many sensors, where they sit and how they are read is your problem. What killed my breakout version was everything other than the trace:

**The Earth.** A straight wire makes 200 µT per amp at 1 mm, and less as you back away. By the time the sensing element is 2 or 3 mm from the copper, 50 mA is worth about 4 µT. The Earth's field is around 50 µT and changes sign when I turn my wrist, so my reading was mostly a compass. I'm happy to press a ZERO button now and then, but zeroing once and then tilting the pencil must not bring the problem back. Waved about in clear air after zeroing, it should wander by less than the equivalent of 40 mA. Mains hum from the bench shouldn't make the number dance either.

**The tool itself.** Its own supply currents make fields by the same law as the trace I'm sniffing, and so does anything magnetic riding along with it. A steady field I can zero out. One that varies with the display brightness, or a bit of steel that bends the Earth's field differently as I turn, I can't.

**The nose.** Distance is everything, and the sensing element is buried somewhere inside its package, not at the surface. A blunt nose with the chip lying flat gets closest but won't fit between tall parts; a slim one fits but gives signal away. I lean towards slim. Choose, and tell me why. Whichever you pick, tell me which way to hold it across the trace so I can put a mark on the case.

On the handle I'd like a little monochrome OLED with a signed bar and a number, quick enough to feel live as I slide along a trace. Give me sound as well, with the pitch following the magnitude, because my eyes are on the board. Besides zero and power I want one more button for an AC mode: I chop the bench supply at a few hundred hertz, and the tool shows only the part of the field at that rhythm, which should bury everything the Earth and the bench throw at it. Tell me what frequency to set and I'll set it. It still has to show which branch carries more; in that mode I can live without the arrow.

Power is a small lithium pouch cell, around 300 mAh, charged from USB-C at no more than 150 mA. I'd like about five hours of use from a charge. It should switch itself off when I forget it, and still have most of its charge after six months in a drawer. Measuring while charging isn't required. USB should also let me load firmware; any microcontroller you like.

Shape is the other half of the design. The last 35 mm of the board should be a tongue no wider than 8 mm that can reach between electrolytics. The USB connector goes at the far end. Overall length up to 140 mm, the handle part no more than 22 mm wide so that it still feels like a pencil, if a fat one. The case is 3D printed with a thin plastic cap on the nose, about 0.3 mm. Boards I probe are at 60 V or less, never mains, but the tip will be pushed against live copper, so nothing conductive may be exposed at the nose.

Two layers would be lovely, but not at the cost of the measurement.
