# Low-delay analog servo for locking a diode laser to a cavity

Our Pound-Drever-Hall lock runs out of phase at about 1 MHz, and the digital lock box is the reason. I want an analog replacement that closes the loop at 3 MHz. The number that matters most is delay: under 20 ns from error input to fast output, everything included. That already costs 22 degrees at 3 MHz, and the laser and the cables take their own share.

The error signal comes from our mixer on SMA, 50 ohm, ±0.5 V at most. Two outputs:

- Fast, to the laser's current modulation input: ±1 V into 50 ohm. Proportional gain from 0.1 to 5, an integrator corner selectable from 10 kHz to 1 MHz, and a phase lead that can be switched out. Four or five settings of each will do.
- Slow, to a piezo driver: ±10 V into 1 kohm or more. This is a second integrator that takes over the drift below about 100 Hz.

Input noise should stay under 5 nV/√Hz above 1 kHz. Offset needs trimming to well under a millivolt.

Three TTL inputs on BNC, from the experiment's sequencer: lock on, hold, and reset. During hold the error signal is garbage, for up to 20 ms, and both outputs must stay within 10 mV of where they were, including the step at the moment of switching. This is where I expect trouble. The switches for hold and corner selection hang on the most delicate nodes in the loop; they inject charge, add capacitance, and leak.

A microcontroller of your choice finds the lock again when it drops. It sweeps the slow output, watches a 0 to 5 V cavity transmission signal, and engages at the right moment. It also sets gains and corners over USB. While locked it must be silent: I don't want to find its clock, its supply or the lab PC's ground in the laser spectrum.

Power is ±15 V from a linear lab supply, 400 mA per rail. The board goes in a closed metal box without a fan, signal connectors on the front, power and USB at the back. The photodetector, the mixer and the piezo driver already exist.
