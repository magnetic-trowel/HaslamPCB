# Drive board for second-hand free-piston Stirling cryocoolers

Small Stirling coolers taken out of old cellular filter cabinets keep turning up at our science club. They reach liquid-nitrogen temperature in under an hour with nothing but electricity, which makes them wonderful for showing superconductors to students. They almost always arrive without their controller. We want one board that drives the common sizes, 80 to 150 W, and that a careful sixteen-year-old can run without wrecking the cooler.

Electrically, a cooler is just two wires. Behind them is a coil, a magnet and a piston bouncing on a spring at its own resonance, somewhere between 45 and 65 Hz. It wants a clean sine wave of adjustable amplitude and frequency. The largest we have takes 28 V rms at up to 6.5 A rms, 9 A peak. The cooler lead is about a metre of ordinary cable, so please put a filtered sine on it rather than raw switching edges; there is a radio club in the next room.

Supply is a 48 V bench or rack unit, 44 to 56 V, good for 5 A. We would also like to run the smaller coolers from 24 V and accept less power. A single-phase load draws its power in pulses at twice the drive frequency, and cheap supplies do not enjoy that.

The part that worries us is the piston. Drive it too hard and it hits its end stops, which you hear once or twice before it is scrap. There is no position sensor, so the board has to work out stroke from the voltage and current on those same two wires, in the middle of all the switching, well enough to hold back before contact. The safe stroke is smaller when the cooler is warm, so starting is a slow ramp. A small DC component in the output pushes the piston off centre and eats the margin on one side, so we need that below 50 mA. Each cooler gets its own stored settings after a calibration session.

The cold tip carries either a four-wire Pt100 or a silicon diode sensor run at 10 uA, on a 1.5 m cable that ends up lying next to the motor lead. Near 77 K the diode changes by about 2 mV per kelvin and the Pt100 by about 0.4 ohm. We want the tip held within 0.3 K of the setpoint, from 60 K up to room temperature.

Nearly all the input power comes out at the warm end. A 12 V fan of up to 1 A with a tachometer, supplied by this board, cools it, along with a thermistor and a normally closed thermostat. An open thermostat, a stopped fan or an output overcurrent must stop the drive without relying on firmware. After any trip it stays off until somebody presses reset.

For controls we would like a knob, start and reset buttons, a small I2C display on a header, and USB to a laptop for logging and firmware. That laptop is often plugged into the projector and mains earth, so consider what happens when it meets the 48 V supply.

We solder reasonably well, but would rather hand-fit only connectors and large parts. The board bolts into a ventilated metal box in a 15 to 35 C room, with power and cooler terminals at one end and sensor and USB at the other. Processor, bridge, filter and measuring method are your decisions.
