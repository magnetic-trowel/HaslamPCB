# Four-channel platinum thermometer bridge for a bath calibration bench

Customers' platinum probes are compared here in a stirred liquid bath against one whose calibration we trust. The resistance bridge that does it is dying, and this board replaces it in our small calibration lab.

What is wrong with the old one explains most of what follows. It energises only the probe it is reading. When it moves to the next channel that probe starts warming in its own measuring current, and the reading creeps by a millikelvin or two for the first minutes. It also shows an offset that wanders when somebody opens the door, and it picks up the bath heater every time the thyristor controller fires.

**What gets connected**

- Four probes, four-wire, each on up to 5 m of screened cable with as much as 2 ohm in every conductor. They are nominally either 25 ohm or 100 ohm at 0 °C, never mixed in one run. One of the four is our known probe.
- One reference resistor, a four-terminal 25 or 100 ohm standard in its own block, matched to the probes in use and swapped by hand. It is not part of the board. We know its value and temperature coefficient.
- A laptop, by USB. The board should appear as a serial port and take its power from there, under 400 mA at 5 V.

Most probe tails end in bare tinned or gold-plated copper wire. I need terminals for five wires per probe (four plus screen) that a technician can use all day, and that don't create a new thermocouple problem.

**What it has to do**

Bath temperatures run from -40 to 150 °C, so a probe reads between about 0.84 and 1.6 times its ice-point value. For every channel I want the ratio of probe to reference resistor, with all four refreshed at least every 40 seconds.

The sizes are unfriendly. At 1 mA a 25 ohm probe gives 25 mV and moves about 100 µV per kelvin, so a tenth of a millikelvin is 10 nV. These are my targets, each for a one-minute average:

| | Target |
|---|---|
| Scatter, 25 ohm probe at 1 mA | 0.1 mK standard deviation |
| Two channels compared, probes nearly equal | agree within 1 ppm |
| Ratio anywhere from 0.8 to 1.6, after calibration | within 5 ppm |

The first two matter most, since our daily work is comparison. I check the third with a resistor set, and a stored correction is acceptable if it stays put for a year between 18 and 28 °C.

A platinum probe and its leads can easily contribute 10 µV of thermoelectric voltage. It changes slowly, so I want the current reversed every few seconds and the two halves combined. Please send me the forward and reverse values as well as the ratio, because a bad connection shows up there first.

I also need to measure self-heating rather than guess at it. The current should be selectable as 1 mA or 1.414 mA, which doubles the power, on all channels together. Whichever is chosen, the heating in every probe must stay the same whether or not that probe is being read, and through the reversals too. An unplugged or broken probe should be flagged, not reported as a temperature. It would be nice if it didn't spoil the other three, but I know that may conflict with how you keep them all warm, so tell me which way you went.

**Where I expect trouble**

One nanoamp of leakage through a 100 ohm probe is 100 nV, a quarter of a millikelvin, and leakage in channel switches doubles every ten degrees or so. Reversal helps only with the part that stays constant.

Copper meeting other metals makes microvolts per degree, so a warm regulator or processor on one side of the input section will write its own temperature into the data.

The probe sheaths touch an earthed bath with a mains heater and stirrer in it, and the laptop is often earthed somewhere else. The measuring side therefore has to be isolated from USB. This is for ground currents and noise, not shock protection. The isolated supply must not push its own switching current out through the probe cables and back through the bath.

**Practical points**

It will sit on the bench in a closed diecast box, no fan, with probe and reference terminals along one long side and USB on the opposite side. Inside there is room for a board of 180 x 110 mm and 35 mm of height. Half an hour of warm-up is fine. I'd like two or three status lights and no display.

Conversion to temperature happens on the laptop. The current source, the switching scheme, the converter and the processor are yours to choose, as is the way you get the ratio. The absolute value of the current needs to be good only to 0.5 %; what counts is that probe and reference see the same one.
