# 600 W totem-pole PFC stage for a control laboratory

In our power electronics course students write the current loop of a power factor corrector themselves, compile it, and watch what happens. The demonstration boards we have tried hide too much and die at the first mistake. This one must show its workings and survive bad firmware.

**Conversion.** Input is 90 to 264 VAC, 50 or 60 Hz, single phase. Output is 390 VDC, not isolated, at up to 600 W into an electronic load. At 90 V that is about 7 A rms at the inlet. The syllabus fixes the topology: bridgeless totem pole in continuous conduction, a GaN fast leg and a silicon line-frequency leg. We expect 97.5 % efficiency at 230 V and full power, and current distortion below 5 % from half load upward.

**Control.** The board accepts our TMS320F280049C controlCARDs (180-pin type). Overcurrent, bus overvoltage and overlapping gate commands must be stopped by hardware the students cannot reprogram.

**The measurement we care about.** Inductor current must be faithful through the line zero crossing, where this topology tends to spike. The sensor will sit beside a node that swings 390 V in a few nanoseconds. If that couples in, students will tune their loops against an artefact.

**Safety and access.**
- Laptop and oscilloscope connections need reinforced insulation from the mains. The controlCARD's own USB isolation does not count.
- Line voltage, line current, inductor current and bus voltage should appear on BNC connectors as isolated, low-voltage scaled signals, the inductor current with enough bandwidth to show its switching ripple.
- The switch node may stay on the live side as a shrouded point for our high-voltage differential probe. It must not degrade the switching.
- Inrush must stay harmless when the mains is applied at its peak, or returns after a brief interruption.
- After disconnection the bus must fall below 60 V within 30 s with the controller dead or absent, and a lamp must show whenever it is above that.

The board will be mounted under a clear cover, with mains and DC terminals on one side and everything a student touches on the opposite side. Include fusing and an EMI filter aimed at class A limits; no certification. The rest is yours to choose.
