# Torque telemetry collar for a spinning 40 mm shaft

The strain gauges are already bonded to our test-bench shaft: one full 350 ohm bridge, four wires, 2 mV/V at full torque. What our student team doesn't have is a way to get the signal off it while it spins. Batteries last one session and then someone has to strip the guard off, so this board must live on the shaft and take its power across an air gap.

**Where it sits.** The board screws to the side of a split aluminium clamp collar. The shaft can't come out of the bench, so the board has to slide on from the side: a rigid U or C shape, one piece, opening at least 41 mm, outside diameter no more than 90 mm. Parts can be 6 mm tall. It turns at up to 3000 rpm, which at 30 mm radius is about 300 g outward, so nothing heavy should depend on its solder joints alone. We'll balance the collar around the finished board.

**Power.** A stationary coil faces the board across 5 mm. A teammate is building that side, an unregulated driver somewhere between 100 and 500 kHz. Choose the frequency and tell him what field and coil shape you need. Your half is the pickup coil, printed on the board or wound and glued on, and everything after it. His coil also has an opening to get past the shaft, so the coupled voltage drops to about half once per turn, and shaft wobble adds a bit more. We also calibrate with dead weights at standstill and turn the shaft slowly by hand, so the board has to work indefinitely parked at the worst angle. At the best angle with no load the voltage will be much higher, and it must not kill anything.

**Measurement.**

- 1000 samples a second, usable torque bandwidth 200 Hz
- noise no worse than 1 part in 10,000 of full scale, rms. With 3 V on the bridge that is 0.6 µV
- electronics zero drift under 0.05 % of full scale as the shaft warms from 20 to 60 °C
- a shunt calibration we can trigger remotely
- shaft temperature near the gauges, to about a degree

**Radio.** Every sample goes to a receiver on a laptop 3 m away, next to a motor inverter. Lost packets are tolerable if we can tell which samples are missing; duplicates or silent gaps are not. We know the nRF52840 and have dongles for it, so please use that chip or a module with it.

The part I'm nervous about is that the bridge amplifier shares a small ring with a coil full of power at hundreds of kHz. Any pickup that gets rectified in the front end looks exactly like torque. And whatever the once-per-turn power dip does to the reading lands at 50 Hz at full speed, right where our real driveline vibration is, so we couldn't filter it out afterwards. The steel shaft and aluminium collar will also pull at both the coil tuning and the antenna.

**Budget.** About 60 euros in parts per board, five boards, assembled except for the coil and gauge wires. We'd like two layers but will pay for four if the noise needs it. Leave us a wired way to load firmware. The driver, the receiver and the PC software are ours.
