# Transmitter board for a no-contact brine conductivity probe

Ordinary conductivity probes have metal faces that sit in the brine, and at our geothermal plant they scale over in a fortnight. We have moved to plastic probes with two buried coils. One makes a current flow round through the brine, the other picks it up, and no metal touches the liquid. The electronics that came with them drift, and I can't get spares, so I want our own board.

**The probe.** Two identical ring coils, 100 turns each, and a two-wire PT1000 for temperature, all on one 5 m cable. Each coil has its own screened pair. The current in the brine depends on how salty it is, on the volts I put on the first coil, and on the shape of the probe, which works out at a cell factor of about 3 per cm. Somewhere between 2 and 20 kHz suits these coils.

**What it has to read.** 1 to 1000 mS/cm, with the brine anywhere from 5 to 130 °C. On the display I want 1 % of reading above 20 mS/cm, and within 0.2 mS/cm below that, before temperature correction. It must also show the value corrected to 25 °C. Brine changes roughly 2 % per degree, so half a degree of error costs as much again. I set zero with the probe hanging dry in air, and span with one known solution. After that I don't want to touch it for six months.

**What it connects to.** The cabinet has a 24 V DC supply, 18 to 30 V in practice, shared with solenoid valves that kick it. The reading goes to the control room as 4-20 mA over about 300 m of cable, into as much as 500 ohms, and I choose which readings 4 and 20 mA stand for. The board powers that loop itself. The loop must be isolated from both the 24 V and the probe, because the grounds at each end don't agree and the last unit put a hum on the signal. If a coil or the temperature sensor goes open circuit, send a current below 3.6 mA so the operators see a fault, not a believable number. I also need a small display on a ribbon and three buttons, to calibrate without a laptop.

**Where I think the trouble is.** With 2 V on the drive coil, weak brine gives something like 70 nA out of the pickup coil, and strong brine a thousand times that. At 10 kHz a single picofarad between the two sides passes more than the weak brine does. The two circuits sit side by side in the cable, on the terminals and on your board. A steady leak I can zero out in air. One that moves when the cabinet warms up, or when the terminals get damp, I can't. The pickup also has to ignore the variable-speed pumps running in the same trench.

The board goes on DIN-rail standoffs in a sealed cabinet, -10 to 60 °C, 130 x 90 mm at most. Put the probe terminals on one long edge, and the supply and loop terminals on the opposite one. The air here carries hydrogen sulphide, which blackens copper and silver, so the board will be coated.

How you drive the coil, recover the signal and cover the range is up to you, and so is the processor. I don't need wireless, data logging or a relay.
