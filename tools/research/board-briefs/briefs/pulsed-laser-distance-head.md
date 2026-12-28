# Two-nanosecond laser rangefinder board for a student project

The board is a direct time-of-flight distance head: fire a short infrared pulse, catch the echo, time it. Five students demo it on a mobile robot in the spring, then next year's group takes over the design. We can afford one board spin, at about 90 euros a board for ten, not counting the laser and detector.

What it has to do:

- 0.5 to 30 m, on anything from a white wall to a dark 10 % target
- within 2 cm after calibration, repeatable to 1 cm, at 100 readings per second (averaging many shots is fine)
- 5 V in from the robot, 300 mA at most, on the same cable as a 3.3 V UART

The laser is a 905 nm pulsed diode giving about 50 W for 2 ns, which takes tens of amps. Our safety officer has signed off no more than 150 nJ per pulse and 5000 pulses per second. That must stay true with any single component failed or our firmware crashed, so a stuck trigger can't be allowed to give a longer pulse or a faster rate. A key switch must also cut the laser's energy supply.

A 25 mm lens sits in front of each of the laser and the detector, in a printed holder, with the two optical axes 32 mm apart. A light baffle comes down onto the board between them. Focusing and alignment are ours, and we'll solder in the laser and detector.

Our worry is the first few nanoseconds. A white wall at 30 m returns a couple of microwatts. The laser current switches three centimetres away, and any of it that reaches the receiver looks exactly like a close target. A near white target also comes back thousands of times stronger than a far dark one, and on last year's breadboard that alone moved the reading by over 10 cm. We need some way to correct for it.

PIN or avalanche detector, timing chip or something else, pulser circuit and microcontroller are your call, as long as we can program it in C with free tools. We'd like to be able to scope the start and echo signals. Indoor use only.
