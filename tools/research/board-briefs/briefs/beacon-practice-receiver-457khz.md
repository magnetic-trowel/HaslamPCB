# Three-antenna 457 kHz receiver for avalanche search training

On an avalanche search course, students practise with ordinary beacons buried in a field, and the instructors want to show what a searching beacon actually hears: how the signal follows curved flux lines, and why it can peak in the wrong place right above a deep burial. Commercial beacons hide all that behind one arrow. This handheld unit shows all three antennas separately and records them for the debrief. It is a teaching instrument, never rescue equipment. The board and the start screen must both say so.

**What it receives.** Standard beacons send an unmodulated 457 kHz carrier, within 80 Hz of nominal, keyed on for at least 70 ms roughly once a second. Several may be transmitting at once, overlapping, each slightly off frequency. Software sorts them out, so every channel has to deliver amplitude and phase across the whole tolerance band, sampled together.

**Range.** With a healthy transmitter in the best alignment we want to see it at 40 m on open snow, where the field is only about 10 nA/m (some 13 femtotesla). We also want honest readings at half a metre. The field falls with the cube of distance, so that is about 114 dB before counting strong and weak beacons, and a channel that clips near the burial teaches the wrong lesson. If gain changes in steps, the log must record it. Direction in the horizontal plane should be good to 15 degrees at 10 m. The live view refreshes ten times a second, holding the last value between pulses.

**Antennas.** Three ferrite rods at right angles, mounted on this board. Two can lie flat; the upright one has to be short, because the inside of the housing is 120 x 70 x 28 mm. Bought or wound to a drawing are both acceptable. The rods couple to each other and to nearby metal, copper in the board included, and that bends the indicated direction. We can calibrate some of that out if it stays constant.

**Everything else on the board**
- a sunlight-readable monochrome memory LCD, about 2.7 inch, on a flex cable
- a small speaker for the search tone, plus a headphone jack
- three buttons that work with gloves
- microSD for logging all three channels, at least 500 complex samples per second each, for a full day
- USB-C for charging and copying logs

It runs from one protected 18650 cell, nominally 3 Ah, and must last a ten-hour course day at -10 °C. We count on 60 % of rated capacity in the cold, so the average draw has to stay under about 170 mA. It works from -20 to +45 °C and gets wet.

Our first attempt used a development board and a ready-made radio front end. The noise floor rose by 30 dB whenever the display refreshed, and a converter harmonic sat close enough to 457 kHz to look like a beacon. That is the main thing to get right: the display, card, speaker amplifier and power conversion all run while the receiver listens, a few centimetres from the rods. The unit must also never emit a 457 kHz signal of its own, since real beacons may be in use nearby.

Receiver architecture, converter, processor and supplies are your choice. We would like a way to inject a known test signal into each channel in production. Wireless and GPS are not wanted.
