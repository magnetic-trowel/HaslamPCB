# LED driver and dose monitor for a small UV-C water disinfection reactor

The reactor is a quartz tube with twelve 275 nm LEDs around it, treating up to 2 litres a minute for a cabin that drinks from a stream. A mechanical restrictor caps the flow. The board runs the LEDs, measures the UV that actually gets through the water, and holds the outlet valve shut unless that measurement is good. LED current proves nothing by itself: cloudy water, scale on the quartz and ageing LEDs all cut the dose without changing it.

**LEDs.** They sit off the board on two water-cooled aluminium carriers, wired as two strings of six on 30 cm leads. Each LED drops 5 to 7.5 V, so a string needs 30 to 45 V. New LEDs will run at about 150 mA. As they age the control loop may raise that to 250 mA at most. Nearly all of it becomes heat, so I also want a thermistor input from each carrier and a cut-off at 60 °C. A string that goes open or loses one LED to a short should be reported.

**Dose sensor.** A silicon carbide photodiode in a TO-18 can looks through a quartz port on the far side of the water. It is on this board, because the board bolts across the port. Expect about 100 nA at 1 mW/cm², and signals from 2 to 200 nA. I need 2 % repeatability at 50 nA and a response within 100 ms. Those nanoamps share the board with 20 W of switching boost converters. The reactor is cold and the cupboard damp, so condensation is normal, and a gigohm of surface leakage across a few volts is already several nanoamps of false light. Stray UV-C there also degrades ordinary plastic in time.

**Sequence.** A tap opening closes a pressure switch, which is a dry contact on 2 m of cable. The board first checks that the sensor reads dark, lights the LEDs in still water, confirms the dose signal within two seconds, then opens the valve. A Hall flow meter (5 V supply, open collector pulses) must then show flow within three seconds. Otherwise the LEDs go off, because still water doesn't cool them for long.

**The valve** is 12 V, normally closed, 8 W, on 2 m of cable. It must close within 200 ms if the UV signal falls below a threshold, and that path must not rely on firmware. A hung processor, a dead supply, a disconnected or shorted photodiode and a sensor amplifier stuck high must all end with the valve shut, or stop it opening next time. Consider a failed valve switch too. A lid switch kills the LEDs directly in hardware, since 275 nm injures eyes.

**Supply** is a 12 V battery charged from solar: 10.5 to 15 V, occasionally connected backwards. At full power expect 2.5 to 3.5 A including the valve. Idle, which is most of the day, I'd like under 1 mA.

Three lights: ready, treating, fault. Add a serial header for calibration and logs. The threshold is set once per reactor against a reference meter and must survive power loss.

Processor, LED converter arrangement, amplifier and interlock logic are up to you. The photodiode will be fitted by hand. The board goes in a closed plastic housing without airflow, up to 40 °C ambient. The mounting side should be free of tall parts, with all cables leaving along one edge.
