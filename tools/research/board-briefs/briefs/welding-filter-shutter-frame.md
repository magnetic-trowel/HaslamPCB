# Electronics frame for an auto-darkening welding filter

A friend makes replacement filter cassettes for welding helmets and buys in the electronics, which keep getting worse. He'd like his own, but I've never built anything that sleeps for years and then reacts in microseconds.

First, what it isn't. The glass stack includes a passive filter that blocks UV and infrared at all times, powered or dead, and he gets the whole cassette certified. Our board only handles the visible part, switching the liquid crystal from its light state to dark. Still, a late or missed arc is a nasty flash, and flickering clear mid-weld is worse.

The shutter is two liquid-crystal cells wired together, about 100 nF in total. It is clear at 0 V. To go dark fast it wants roughly 30 V for the first couple of milliseconds, then an alternating square wave of 8 to 14 V at around 45 Hz to stay there; the exact level sets the shade. Leftover DC slowly ruins the crystal, so the average should stay under 50 mV. I'd like the full 30 V on the glass within 20 us of light hitting a sensor, which leaves the crystal most of a 100 us budget. By my sums that's a gulp of 150 mA, which no coin cell will supply.

Sensing is by photodiodes facing the work, two or four, your call. They need to catch a 10 A TIG arc from half a metre, off to one side. That arc is dim and quite steady once lit, so looking only for flicker won't hold it. It shouldn't trigger on sun through the workshop door, mains lamps or cheap LED lights. TIG sets also start the arc with a high-frequency, high-voltage spark a metre away. Going dark for a moment is fine; locking up or going clear is a failure.

Three small knobs along the top: shade, sensitivity, and the delay before clearing, 0.1 to 1 second. The delay has to ride through the gaps in pulsed welding.

Power is one CR2450 lithium cell, replaceable, plus a thin solar cell of about 55 x 15 mm on the front. The arc lights the solar cell, so I'm hoping it carries most of the dark time, when the shutter takes a milliamp or two. Three years on one battery is the goal, at about an hour of arc a day. The cell is good for around 600 mAh, so I worked out 10 uA in total while awake and clear, and 1 uA or so asleep in a drawer. It should wake by itself in a lit workshop, and be ready before anyone can strike an arc. A tiny low-battery light, visible inside the helmet, should come on well before it gets slow.

The shape is the odd bit. The board is a frame, 104 x 84 mm outside, with a 98 x 44 mm window for the glass. The window sits low, leaving 30 mm above it, 10 mm below and only 3 mm each side. There is 6 mm of height for everything including the board, and the battery alone is 5 mm thick. Sensors, solar cell and knobs belong in the top strip; the shutter's wires can solder on anywhere.

It lives in a helmet: sweat, grinding dust, -5 to 55 C, dropped daily. Two layers and cheap parts, please. A microcontroller is optional. Would you put one in the path that turns the glass dark?
