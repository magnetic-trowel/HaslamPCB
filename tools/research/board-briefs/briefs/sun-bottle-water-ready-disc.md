# Sun meter for water bottles, no battery

Clear bottles left in the sun on a roof make water safe to drink, if they stay out long enough. The little solar gadget that told our village when a batch was ready has died, and it was moulded shut, so I'm making a replacement I can build by the hundred for a few dollars each.

It's a round board, 34 mm at most, sealed under a clear cover that passes ultraviolet. It lies among the bottles, face up, adds up the UV-A they've received, and shows an obvious "ready" mark. The target is 500 kJ/m² of UV-A. That's about six hours of moderate sun at 23 W/m²; strong sun gives 50, heavy cloud nearer 5, and then it can take two or three days. I want to adjust the target when I program the boards.

There's no battery to replace, so the light it measures also has to run it. Overnight it goes dead and must still know yesterday's total in the morning. Dawn and passing clouds will switch the supply on and off slowly, many times, and none of that may corrupt the count or add to it.

**Being wrong in one direction only.** A false "ready" makes a child ill; a late one costs an hour of sun. So it may read up to 30 % low but never high.

Two things push it the wrong way. A small UV photodiode gives tens of nanoamps under cloud, so leakage through a capacitor or a damp board looks like dose. And sunlight holds about twenty times more visible and infrared than UV-A, so a sensor that responds even slightly to those will flatter itself.

**Reset.** Turn it face down for five seconds. That's also when its power disappears, and it must not confuse this with nightfall. It only has to work in daylight and the hour after sunset. If someone forgets, yesterday's "ready" must not vouch for today's bottles: once it has shown ready, the next morning starts from zero.

The mark has to be readable in full sun by someone who can't read, and for an hour after sunset. LED, small display or something mechanical, I don't mind.

Expect 70 °C on a tin roof, dew every morning, and rain. I'll seal it myself, but need a way to program and calibrate first.
