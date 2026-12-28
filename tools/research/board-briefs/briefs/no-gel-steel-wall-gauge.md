# Handheld wall thickness gauge for painted and rusty steel, no gel

An ordinary ultrasonic gauge needs gel and usually a patch of bare metal. On the tanks, pipe racks and ship plate I inspect, that means scraping, measuring, cleaning and repainting, forty times a day, often overhead. An electromagnetic gauge doesn't touch the sound at all: a flat coil under a strong magnet makes the steel surface itself vibrate, and the same coil hears the echo from the far wall. Commercial ones exist and cost more than my van. I want to build a modest one, with the coil printed directly on the circuit board.

**What it should measure**

Carbon steel from 3 to 50 mm, through up to 0.5 mm of paint or tight rust, on surfaces from -10 to 60 °C. Resolution 0.1 mm. After I zero it on a step block of the same steel, readings should be within 0.1 mm or 1 %, whichever is larger.

Shear waves travel at about 3.2 mm per microsecond in steel, so a 3 mm wall answers after 1.9 µs and a 50 mm wall after 31 µs. One tenth of a millimetre is 62 ns of round trip. I expect to work somewhere between 3 and 5 MHz, in bursts of two to four cycles.

**Why it is difficult**

This principle is terribly inefficient. The coil wants something like 300 V and 10 A peak during the burst, and what comes back is on the order of 10 µV across the same two terminals. That is a ratio of about 150 dB, and for the thinnest wall there is barely a microsecond between the end of one and the arrival of the other. A tuned coil gives more signal but goes on ringing, and left alone it would ring for ten microseconds or more.

I'd like to see the first echo from 3 mm. If that proves out of reach, 5 mm for the first echo is acceptable, provided thinner plate can still be measured from the spacing between later echoes. Corroded back walls scatter those later ones, so it is second best.

Averaging helps with noise: around 500 bursts a second, 128 to a reading, four readings a second. It does nothing about interference that repeats with every shot, and that includes our own high voltage supply, display and processor.

**Coil and magnet**

The coil sits at one end of the board, as near the steel as you can safely get it, inside a 20 mm circle, with a thin replaceable wear sheet over it. A 20 mm diameter, 10 mm thick neodymium magnet is held by the housing directly behind it on the other side of the board. Every millimetre between coil and steel costs a lot of signal. Any other copper under the magnet steals from the coil, because the field does not care which conductor it finds.

Even through the board the magnet pulls towards bare steel with about 5 kg. The housing takes that load, not the board, but the board will feel the knocks. The field also reaches well up the handle, and parts with ferrite in them may not behave as their datasheets say anywhere near it.

I'd like coil designs to be easy to change. If you see a way for me to try another winding without redoing the whole instrument, good, but not at the price of a connector that spoils the recovery time.

**The rest of the instrument**

- A small SPI colour display, about 2 inches, on a flex or header. It shows the thickness in large digits and the echo trace underneath, because I don't trust a number without seeing the echo it came from.
- Four sealed buttons: power, freeze and store, up, down.
- Room for a few thousand stored readings, each with its trace, read out over USB-C.
- The processor, the converter and whatever does the averaging are up to you. The averaged trace needs to cover at least 40 µs.

**Power**

One protected 18650 cell, 3400 mAh, in a holder so I can swap it on site. Four hours of continuous measuring, which allows about 2.7 W drawn from the cell. Charging is through USB-C at 5 V, 1 A or so. It doesn't need to measure while charging, and I would rather it refused.

The high voltage must fall below 50 V within five seconds of switching off or removing the cell. No contact I can reach, the coil face included, may become live if the wear sheet is torn.

**Shape**

A torch-like body held in one hand, coil at the nose and pointing down, display on top at the other end. Board up to 45 x 160 mm, USB-C at the tail. It gets rained on and dropped into a tool bag; the housing is my job, but keep heavy parts well supported.

Hot pipework above 60 °C, stainless and aluminium, flaw detection and any explosive-atmosphere approval are out of scope for this version.
