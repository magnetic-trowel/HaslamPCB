# Lamp-free chopper block for HP 3400A voltmeters

When one of our calibration lab's nine early HP 3400A true-RMS voltmeters is off the bench, the usual reason is the photochopper: two neon lamps and four photocells in a block on the A6 card. The cells drift, spares are gone, and recalibration won't hold. I want a small board replacing just that block.

One series and one shunt switch chop the thermocouple difference signal; a second pair, in step, demodulates the amplified square wave. Each thermocouple gives about 7 mV at full scale but only 70 µV at a tenth, so added offset must stay below 1 µV from cold start to warm cabinet. The demodulator is AC-coupled and in overload sees 18 V peak to peak, which can settle either side of ground.

The neon oscillator dies with the neons, so the board needs its own clock. The amplifier is tuned for 90 to 100 Hz. Our mains is 50 Hz, so stay clear of 100.

Power comes from the card: regulated -17.5 V and +75 V, no more than 3 mA from either.

The old cells are roughly 6 kΩ lit and 500 kΩ dark, and the servo loop was designed around that. The first transistor version we tried made the needle hunt, and its switching spikes read as signal.

Fit it in 50 x 35 mm, 12 mm high, soldered to the card by short wires.
