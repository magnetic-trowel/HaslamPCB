# Shield for four thermocouples bolted to the same engine

Four type K probes sit on one small generator engine, and I need an Arduino Uno shield that reads them all while the engine is on test: two in the exhaust ports, which reach 1000 °C, and two on the cylinder head. The probes are the rugged sort with the junction welded to the steel sheath, so all four are electrically connected to the engine, and through it to each other and the starter battery's negative.

That last sentence is the reason for the board. We have been through two of the popular breakout modules. On the bench they were fine. On the engine, with a laptop plugged into the Uno, they reported faults, or worse, believable temperatures that were 30 degrees out. The laptop's adapter puts its ground tens of volts of mains-frequency ripple away from the engine, at very little current, and connecting the probes forces that current through the measurement. The signal is only about 41 µV per degree.

So the measuring side must be free to sit at whatever potential the engine is at, isolated from the Arduino. A few hundred volts of functional isolation is plenty; this is not protection against mains, and the silkscreen should say so. The four channels need not be isolated from each other, but during cranking expect up to 200 mV between one sheath and another.

**What I need from it**

- 0 to 1000 °C, two readings per second per probe, resolved to 0.25 °C.
- Board error within 3 °C, excluding the probe, with the shield anywhere from 5 to 45 °C.
- A broken or unplugged probe reported as open within a couple of seconds. Think about this one: because the tips are joined through the engine, a channel with one broken wire may still find a path back through its neighbours and give a number. Input filtering must not upset the detection either.
- Working readings with the engine running. The ignition coil is half a metre away, and the probe leads are 2 m of glass-braided wire.

**Fitting the Arduino**

It should work on both the Uno R3 and the Uno R4 Minima, which are 5 V boards. Take power from the 5 V pin, under 100 mA. Our SD-card logging shield sits in the same stack and uses the SPI pins with D10 as its select, plus I2C for its clock, so please share those buses politely. I must still be able to reach the USB socket, the barrel jack and a reset button.

The probe leads have bare ends, so screw terminals, clearly marked for polarity. We swap probes with cold hands.

**One thing that caught us before**

A thermocouple measures the difference between its tip and the terminals, so the board has to know the temperature of the terminals themselves. When the Uno R3 is fed 12 V, its regulator warms the air under the shield, and any isolated supply on the shield adds its own heat. If the four terminals don't sit at one temperature, or the sensor is somewhere else, we lose those 3 degrees immediately.

Choice of converter, one or several, is yours, as are the isolated supply and the filtering. An LED per channel for "open" would be welcome. No display, no relay outputs, no radio. Two layers if the noise allows it.
