# One-box torque, speed and power meter for the club's motor dyno

No two groups in our robotics club get the same efficiency figure for the same home-built brushless actuator. On our back-to-back dyno one actuator drives, the other brakes, and a torque transducer sits between, read with a cheap load cell amplifier, a borrowed scope and a spreadsheet. I would like one board that sits between the motor controller and the motor and streams to a laptop, so a sweep gives an efficiency map.

The power path goes through the board: battery side in and out, and three phases in and out. The bus is 20 to 60 V and can bounce to 75 V when the brake regenerates. Phase currents reach 50 A peak, 35 A rms for sweeps of ten minutes or more. The bus carries up to 40 A DC. Controllers switch at 20 to 60 kHz, and the newer ones use fast transistors that swing a phase the full bus voltage in about 10 ns.

I want real three-phase electrical power, including what is in the switching ripple, within 0.5 % of reading from 10 A peak upward at power factors down to 0.5. Motors run to about 1 kHz electrical, and at that corner small timing errors matter. Bus power should be as good, so we can separate controller losses from motor losses.

The transducer is a 350 ohm bridge, 2 mV/V, on 1.5 m of shielded cable lying next to the motor leads. Torque should be good to 0.2 % of full scale at 100 Hz bandwidth. The encoder is 5 V, differential RS-422 quadrature with index, 2048 lines, up to 10,000 rpm.

Results go over USB at 1000 complete records a second, with a mode that captures short bursts of raw waveforms for teaching. A student's laptop must survive a wiring mistake on the power side. The board may run from USB or a 12 V adapter.

Teenagers will use it, so make the power terminals big, hard to mix up and shroudable, and show clearly when the bus is live. How you sense current, where you put isolation, and the processor are yours to choose. We can calibrate yearly against a borrowed lab meter.
