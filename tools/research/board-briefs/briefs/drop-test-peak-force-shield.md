# Uno R4 shield: catch the peak force of a drop test

**Request.** Shield for an Arduino Uno R4 Minima that records the force pulse when a packaged product lands on a steel plate. One load cell under the plate. The test bench needs two things per drop: the shape of the pulse, and a peak figure we can put in a report.

**Why not a scale board.** Tried one. Weighing converters give 10 or 80 readings a second. Our typical impact lasts 5 ms, so most drops fell between readings.

**Load cell**
- 5 kN, 350 ohm full bridge, 2 mV/V, four wires plus shield, 3 m cable
- Excited from the board's 5 V, so full scale is only 10 mV
- Compression only in theory. In practice the plate rebounds and the signal swings below zero, and a bad drop reaches 150 % of full scale
- Screw terminals, with the shield terminated as well

**Capture**
- The sketch samples at 10,000 readings/s on the R4's own 14-bit converter, keeping about half a second in memory, including some milliseconds before the hit
- Start comes from hardware: a signal to the Uno when force passes a threshold, adjustable from 6 to 25 % of full scale (the resting plate alone is about 4 %)
- Separately, the shield holds the true peak as a steady voltage until the sketch has read it and cleared it. Hard corners give pulses as short as 1 ms, and there the samples alone can miss the top by more than 1 %

**Numbers**
- Held peak within 1 % of full scale for a 1 ms half-sine pulse
- Held value drifts less than 0.5 % of full scale in one second
- Noise at the converter below 0.1 % of full scale, peak to peak
- After a 150 % overload, readings are good again within 1 ms. The second bounce matters

**Watch out for**
- The R4 usually runs from a laptop's USB port, and its 5 V moves with whatever the laptop is doing. The bridge, the amplifier and the converter all see that supply. A drifting 5 V must not read as a change in force.
- A front end with enough bandwidth for a 1 ms pulse also lets through USB and processor noise that a scale board would average away.
- The cable gets plugged and touched by hand and lies on a workshop floor. Static or a miswired terminal should not kill the amplifier or push an Uno pin outside its supply.
- A cut cable must be obvious to the sketch, not look like zero force.

**Mechanical.** Standard Uno R3 shield outline and header positions. Nothing stacks on top. The USB connector and the reset button must stay usable. Load cell terminals go on the edge away from the USB connector. Two layers, parts on the top side only.

**Zeroing.** Plate and fixture weigh about 20 kg. The sketch subtracts this, but the amplifier must keep enough room for it, and for the rebound, without clipping.

**Yours to decide.** Gain, filter, the way the peak is held and cleared, and which Uno pins to use. We calibrate the finished shield with known weights. If a small LED showing "armed" and "captured" fits, we'd like it. No display, no storage card: results go to the laptop over USB.
