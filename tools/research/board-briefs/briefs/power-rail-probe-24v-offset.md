# In-line rail probe: millivolts of ripple on top of 24 volts

What is really on the rail? Every processor or radio board we bring up raises that question, and nothing on the bench answers it. With a 10x probe, 5 mV of ripple is lost in the scope's noise. The scope's 50 ohm input is quiet and fast, but it takes about 5 V at most and loads the rail with 50 ohms at DC, which is enough to kick a light-load converter out of pulse skipping and change the thing we're measuring. AC coupling hides slow droop during load steps.

What we want sits in the coax between the board under test and the scope. At DC it looks like 50 kohm and subtracts a voltage we dial in. At high frequency it is simply a 50 ohm line. Ripple, droop and nanosecond spikes arrive together at the scope's 50 ohm input at close to full size.

Targets:

- Rails from -24 V to +24 V can be nulled, with coarse and fine knobs. Fine should cover roughly ±0.5 V so that a 5 mV signal can be parked mid-screen without surgeon's hands.
- ±500 mV of signal around the nulled level without compression.
- Attenuation anywhere between 1:1 and 1.3:1, provided it is the *same* at 10 Hz, 100 kHz and 500 MHz.
- Within ±0.5 dB from DC through 10 MHz, ±1 dB to 1 GHz, and no more than 3 dB down at 2 GHz.
- Added noise no worse than 80 µV rms in a 20 MHz bandwidth, referred to the input. That puts 5 mV peak-to-peak ripple about ten times above the probe's own peak-to-peak fuzz.
- After ten minutes' warm-up, the null on a 24 V rail wanders less than 5 mV over the next ten minutes. That is 200 ppm, so the reference and the knobs count, not only the amplifier.

The trouble lives in the handover. Every probe of this kind we know of passes the fast signal through a capacitor and carries DC through an amplifier, and the scope sees their sum. If the two don't fit together you get a shelf or a notch somewhere between a few kilohertz and a few megahertz, precisely where converters switch. It would then look like a fault in the customer's supply. Remember too that the capacitor may have 24 V across it on one rail and 0.9 V on the next. The response must be the same on both. And whatever does the splitting sits in the middle of a 2 GHz line.

**Hot connection is normal use.** People will touch a live 24 V rail with half a metre of coax and the capacitor discharged. For an instant the full step heads for the scope. The reverse happens when a charged probe is then touched to ground. Neither may put more than 5 V peak on the scope's 50 ohm input, even with our power off, and the probe must survive it thousands of times. Whatever limits the voltage has to be invisible at ±500 mV: its capacitance hangs on the 2 GHz path, and any slight conduction near full signal is distortion. Continuous input rating should be ±30 V.

Power comes from USB-C, usually the scope's own front port, so the shield of that cable, the scope's earth and the signal ground are all one node. Aim to use under 100 mA. The 5 V from a scope is a digital supply full of rubbish, and any converter you add for a negative or higher rail would be a second source of ripple inside an instrument built to find ripple. How you arrive at the ±24 V of offset is your decision, with that in mind.

SMA in at one end, SMA out at the other, straight through, knobs and a power LED on top, USB on a long side. It will hang from the scope by its cable, so a small metal box around a board of about 80 x 30 mm is the right scale and weight. Indoor bench use, 15 to 35 °C.

No microcontroller, no display. We have a network analyser and will tune one or two parts per unit if you tell us which and why, but the design should land close without it. Four layers at an ordinary fab, no exotic laminate unless your loss arithmetic says 2 GHz over this length demands it. Probe tips and cables are ours to sort out.
