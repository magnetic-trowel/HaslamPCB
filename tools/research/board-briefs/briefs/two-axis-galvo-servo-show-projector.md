# Two-axis mirror servo amplifier for our projector fleet

The scanner amplifiers are the worst item in my hire fleet of laser-show projectors. They overshoot corners, and a failing one usually takes a galvo with it. I want one my technicians can trim, that never burns a coil.

It drives two moving-magnet galvos. Each coil is about 4 Ω and 100 µH, good for 6 A peak but only 1.6 A RMS. Torque is 2.5 mN·m/A into about 0.04 g·cm², mirror included. Each has an optical position sensor giving two photocurrents, each around 155 µA at centre, whose difference changes by 12 µA per degree. The sensor's light source wants up to 30 mA, regulated so their sum stays constant. Shaft travel is ±20°. Coil and sensor wires share a half-metre cable.

X and Y commands arrive as differential pairs on the standard projector cable, each leg ±5 V. We run 30,000 points a second. A 0.2° step should settle to 1 % within 400 µs without visible overshoot, and a still mirror shouldn't jitter by more than 0.004°. That is under 50 nA of sensor signal, on a board also reversing amps in tens of microseconds.

Supply is ±24 V, 5 A per rail, from a switching unit. Rails moving out of step mustn't throw the mirrors.

Failures matter most:

- Lost sensor signal, broken cable, missing rail, overheated coil, sustained oscillation, or a mirror not following its command: cut that coil's drive and drop the laser-enable output within 1 ms of detecting it. A full-width jump mustn't trip it. The output is 5 V logic, and a cut wire or dead board must read as laser off.
- There is no temperature sensor, so judge coil heating from the current: 4 °C per watt above a 50 °C case. Shut off before 110 °C.
- After a trip, stay off until reset, with a cause lamp per axis.

Each axis needs its own gain, damping, size and centre trims, reachable with the board installed, and test points. Mirror and shaft have a resonance; don't excite it.

No firmware in the loop. The chassis is a thick aluminium plate at up to 45 °C; bolt whatever gets hot to it along one edge. Power stage is up to you.
