# Ten-year lightning strike recorder for a down-conductor

**Purpose.** Crews who look after church spires, radio masts and wind turbines need to know whether a lightning rod was hit since the last visit, when, and how hard, because that decides whether anyone climbs. This board goes in a small sealed plastic box strapped beside the down-conductor. It must work unattended for ten years on one primary lithium AA cell.

**Sensor.** Our flexible air-cored loop closes around the conductor and arrives on 0.5 m of screened twisted pair. It delivers 2 V for every kA/µs of current slope, either polarity, and it has no DC response. Nothing else is wired to the box, and nothing on the board may touch the conductor.

**What it must capture.**

- Peak current from 2 to 200 kA, within 10 %, with polarity.
- Impulse charge over the first 2 ms of each stroke above 20 kA, within 20 %.
- Fronts from 10 µs down to 0.25 µs. The steepest case we design for is 200 kA/µs, which is 400 V from the loop. The slowest small stroke gives about 0.4 V.
- Every stroke of a flash, up to 20 of them, ready again within 10 ms.
- Date and time, drifting no more than two minutes a month.

The first stroke matters most and there is no rehearsal for it. A processor that wakes to find the peak already gone has failed. Storage for 500 strokes is plenty; records must survive a dead battery.

**Energy.** Allow 1.9 Ah usable from the cell after self-discharge and cold. Averaged over its life, including readout and any self-check, I want the board under 12 µA. These cells dislike sudden load after years of idling.

**Readout.** Somebody at the foot of the mast holds a phone against the closed lid and gets the log. There is no connector and no button through the box. NFC suits us, and so does a short-range radio that stays silent until woken. Reading the log with a flat battery would be a real selling point.

**The trap.** The board sits about 10 cm from the conductor. At that distance 100 kA rising in 2 µs induces roughly 10 V in a single square centimetre of circuit loop, and the steepest strokes four times that. The board is itself a pickup coil, at the instant it is trying to measure. It must not record its own wiring, reset, corrupt memory or latch up. Whatever scales and limits the input also has to stay accurate right up to 200 kA. A strike on the next mast, or a static discharge while someone fits the box, must not be logged as a hit.

**Nice to have.** Strikes to tall structures can carry a few hundred amps for hundreds of milliseconds afterwards, often most of the charge, and the loop is blind to it. At our spacing, 200 A makes about 0.4 mT. If you see an inexpensive way to log that within the energy budget, include it and mark the figure as an estimate.

**Environment.** -30 to 60 °C, condensation, vibration on turbine towers. The board should fit a box with 100 x 60 mm inside, cell included.

**Yours to decide.** Processor, wake scheme, front end, and whether waveforms are sampled or only peaks held. Give us a way to inject a known test pulse on the bench, since we cannot order a lightning strike. Loop, box and phone app are ours.
