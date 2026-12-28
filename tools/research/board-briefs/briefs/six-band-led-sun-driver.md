# Constant-light driver for a six-colour LED solar simulator

The xenon lamp in our solar simulator drifts by a couple of percent as it ages and warms. That is more than the differences we want to publish between our experimental solar cells, each about the size of a thumbnail. We are replacing it with six groups of LEDs spanning 400 to 1100 nm, mixed in a glass rod and delivered to a 25 x 25 mm target. The optics and lamp head exist; the electronics to hold each colour steady do not.

The lamp head is a separate, water-cooled assembly joined to this board by cables about 40 cm long. It contains six LED strings, isolated from the heatsink, and six silicon photodiodes, every lead brought out. Each photodiode sits behind a filter on the mixing rod and sees mostly its own colour. The strings differ: depending on colour they need between 5 and 14 V, at up to 600 mA, and all six together never exceed 35 W. At one sun the photodiodes give between 20 and 200 µA, and at full output never more than twice that. The head also has two 10 k thermistors, one at the LEDs and one at the photodiode block.

The quantity to regulate is light, not LED current. For every colour we need:

- drift below 0.2 % over an hour at one sun, starting ten minutes after switch-on, in a room that wanders by 5 °C;
- setting from full output down to 1 %, in steps no coarser than 0.02 % of full output, with drift allowed to rise to 1 % at the bottom;
- at one sun, ripple and noise on the light below 0.05 % peak to peak between 10 Hz and 100 kHz.

The last item rules out PWM dimming. Our faster cells follow it, and the source-meter reading then depends on when it sampled. Any switching converter you use must be invisible in the light too.

Power comes from a 24 V, 3 A desktop supply of ordinary quality. The photodiode signals and the voltage reference share the board with the heat of the LED drive, and any drift in them becomes a drift in the light.

A PC sets the six levels and reads back six photocurrents, six LED currents and both temperatures over USB. The source-meter and the PC are earthed at different points, and we have had mains hum in the cell current from exactly that loop, so the USB side must be galvanically isolated. The source-meter's digital port needs a 5 V logic signal saying all colours are within tolerance, and sends one back to switch the light on and off, with settling to 0.1 % inside one second. Overshoot must stay under 5 %, since excess light degrades some samples.

Two protections should work even if the firmware has hung. Opening the lid switch must extinguish the LEDs, because two of the colours are invisible and bright. An unplugged or shorted photodiode must not drive its string to full current.

The board will live in a ventilated bench enclosure. A quiet fan is acceptable. Whether the loops close in analogue circuitry or a processor, and how the power stage is arranged, are for you to decide. Correcting for overlap between colours, and for the photodiodes' own temperature drift, is our software's job.
