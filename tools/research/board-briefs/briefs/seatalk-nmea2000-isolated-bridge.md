# Inline bridge between a SeaTalk 1 autopilot and an NMEA 2000 plotter

Hi, here's the short version.

**The job.** My boat has a 1990s autopilot and instruments on SeaTalk 1. The new plotter only speaks NMEA 2000. I want a small box spliced into the cable that passes depth, wind and speed one way and lets the plotter steer the autopilot the other way.

**Old side.** Three wires: 12 V, ground, and one data line that every device pulls up to 12 V and any device may pull to ground. 4800 baud, nine data bits, no master. We listen while talking, to catch collisions. Allow for 40 mA of combined pull-up when we pull low.

**New side.** Standard 5-pin Micro-C male, 250 kbit/s, on a drop cable. Draw no more than 50 mA from this network, which runs from 9 to 16 V.

**What worries me**

- If our box dies, crashes or loses either supply, it must let go of the old data line by itself. A stuck line takes the autopilot with it. No legitimate low lasts much over 2 ms.
- The two networks have separate feeds and must stay galvanically isolated.
- Engine starts and pump switching make both supplies ugly. A hobby build misread bits because its thresholds were marginal on a 12 V signal.

It gets potted in a 25 mm bore tube, one cable each end. I need to load firmware beforehand.
