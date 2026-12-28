# Battery nanovolt null detector

This meter sits between two nearly equal voltages and says how many nanovolts apart they are. I compare 10 V zener standards back to back, and I compare low-value resistors by the drop across them. Used nanovoltmeters cost more than my car and are older than it. I want to build my own main board, in a die-cast aluminium box on a wooden bench.

**The measurement.** Two ranges, ±2 mV and ±20 mV, DC only. On the 2 mV range:

- white noise at or below 2 nV/√Hz with the input shorted, everything included, which should give me about 3 nV peak to peak over an hour of 10-second readings
- 1 nV display resolution, up to 10 readings per second when I'm in a hurry
- input bias current under 50 pA, because I sometimes look at a 100 ohm source and 50 pA is already 5 nV there
- zero moving less than 2 nV per kelvin of room temperature, and less than 5 nV over eight hours in a steady room

Gain accuracy I care about much less. Near null, 100 ppm of 10 µV is a nanovolt, so 100 ppm with sane drift is plenty. Don't spend heat on an oven reference.

An uncorrected offset of a few hundred nanovolts is acceptable if it stays put, since I reverse the leads or zero with a short anyway. How the signal is modulated, amplified and digitised is up to you, but a similar instrument I read about missed the bias current figure by a factor of sixty because of the charge its input switches kicked out.

**What gets plugged in.** The input is a pair of bare-copper binding posts on the front panel, joined to the board by a few centimetres of copper wire that I solder myself. Leads are up to 1 m of shielded twisted pair, with a guard/shield post beside them. The metal box is wired to that post and is not earthed, so the USB connector shell and its screws mustn't touch it. Every joint of copper to solder is worth a microvolt or more per kelvin, so a few millikelvin between the two input joints is the whole error budget. Sooner or later I will also connect two 10 V standards the wrong way round. The input must survive ±20 V indefinitely, on or off, without loading the standard by more than 10 mA. The obvious series resistor is a problem: 100 ohms alone makes 1.3 nV/√Hz.

**Floating.** The low terminal may be sitting 10 V from earth, so leakage to earth becomes error current in my leads. I need better than 10 Gohm from the measuring side to the USB side, and total capacitance across the barrier under 20 pF. A laptop charger puts something like 100 V of mains-frequency hash on the USB ground, and across 5 pF that is already 160 nA looking for a way home. The isolation is for the measurement, not for safety; no mains comes near this box.

USB-C goes to a PC for logging: USB 2.0, plain serial port, readings plus settings. The computer's side of the barrier can live off the USB 5 V. Plugging or unplugging that cable must not move the reading by more than 2 nV. The meter also works alone, so give me a header for a small reflective SPI display module (3.3 V, a couple of milliamps) and two panel buttons, range and zero.

**Power.** A two-cell lithium-ion pack, 5 Ah, with its own protection board, on a keyed two-pin connector. It delivers 8.4 V down to 6.0 V. I take it out to charge it, so no charger here. I want 20 hours per charge, which means the measuring side has to stay under about 1.5 W. Reverse connection must be harmless, and I'd like a low-battery warning well before the rails sag.

There's a nasty subtlety in that battery range. An instrument that burns the difference in linear regulators runs hotter on a full pack than on an empty one, and a zero that follows board temperature then creeps for the whole discharge. One builder saw about a nanovolt an hour from exactly this. A switching supply brings its own trouble. The choice is yours, but show me that the heat reaching the input stays constant and arrives at both input joints equally.

The box takes a 160 x 100 mm board, screwed at the corners, with input posts on one short end and USB, battery and buttons on the other. I will fit a small tin can over the input stage to stop draughts, so leave room for one, about 15 mm tall. Room temperature is 18 to 28 °C. Mains pickup in the leads can reach tens of microvolts at 50 or 60 Hz; it shouldn't saturate anything or turn into a slow wobble that looks like drift.

Four layers are fine. I can program whichever microcontroller you choose, provided the debug connector is on the board.
