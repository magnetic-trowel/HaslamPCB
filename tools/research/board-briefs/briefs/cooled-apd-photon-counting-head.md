# Single-photon counting head for a teaching optics lab

Our optics practicals at a small university should include real photon counting: photon statistics, the inverse-square law with single photons, and eventually coincidences between two heads. Commercial modules cost more than our yearly budget, and I can't hand one to a room of nineteen-year-olds who will leave the lights on. So I would like our own head, one board per detector, that we can build half a dozen of and repair.

The detector is chosen: a Laser Components SAP500T8, a 0.5 mm silicon avalanche photodiode in a TO-8 can with a two-stage cooler and a thermistor inside. It breaks down at about 125 V at room temperature, varying by some volts between samples and falling about 0.35 V for every degree it is cooled. Biased a few volts above that point, one photon starts an avalanche that keeps going until something pulls the voltage back down.

A single large resistor would do that, but recovery takes about a microsecond and the sensitivity creeps back during it, which makes nonsense of the statistics lab. I want active quenching: detect the avalanche, drive the diode below breakdown, hold it there for a set time, then restore it quickly and cleanly.

What it should achieve:

- Overvoltage adjustable from 2 to 8 V, so the quench has to move the diode by at least 12 V to get safely under breakdown.
- Dead time adjustable from 50 ns to 1 µs, repeatable from pulse to pulse.
- Useful counting to 1 million counts per second.
- One output pulse per avalanche, about 20 ns wide, at TTL level into 50 ohms at the end of 3 m of coax, on a BNC. Two heads will feed a coincidence unit, so the leading edge should add well under 1 ns of jitter to the diode's own.
- Detector held anywhere from room temperature down to -15 °C, steady to 0.1 °C, in a 22 °C lab. The datasheet does not give the thermistor's curve; we will measure our first detector, so assume the range may need changing afterwards. Dark counts should then be a few hundred per second or lower.

The bias has to reach any sample of the diode at any of those temperatures, say 95 to 145 V, and stay within 50 mV over a lab session. Drift there looks to students like a change in the light. The cooler inside the can is delicate: 1.98 V and 1.4 A are its absolute limits, and the drive must be unable to exceed them whatever a knob is set to. The can bolts to an aluminium front plate that carries the cooler's heat away, and nothing else on the board should be warming that plate.

Power is a 12 V, 1 A plug-in adapter, the cheap switching kind. There is no computer in the head and I would prefer no firmware. Bias, dead time and temperature are set by trimmers or knobs, with test points a student can read on an ordinary multimeter without disturbing the detector. A light that says "at temperature" and another that says "overload" are enough of a user interface.

Two difficulties worry me. The first is that the avalanche appears as tens of millivolts in a nanosecond or two on a node that you then slam by a dozen volts. The sensing has to catch the first and not be fooled by the second, on the way down or on the way back up. Every picofarad hung on that node, and every nanosecond of delay, puts more charge through the diode, and more charge means more false after-pulses. The other is company: an amp or so of cooler current and a high-voltage converter live on the same small board as that threshold.

Then there are the students. With the lid off in a lit room the diode will fire as fast as it is allowed to, and its average current rating is only 200 µA. It must survive that for an hour with nobody watching the overload light, and return to normal by itself. The bias supply should also be too feeble to hurt anybody who pokes it.

The board goes in a die-cast box with the detector looking out of one end and the BNC and power jack at the other. Around 100 x 60 mm would suit the boxes we stock. Four layers is fine. How you do the quench, the timing and the cooler drive is your business; the counter, the optics and the box are mine.
