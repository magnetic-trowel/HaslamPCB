# Load and sensor simulator for bench-testing V8 engine computers

A repaired engine control unit has to be proven before it ships, without an engine. This board stands in for one: realistic loads, believable sensors, and a USB report of what each output did. Our existing generator makes the crank and cam signals; its 0-5 V tooth signal is the time reference.

**ECU outputs to be loaded**

| Qty | Type | Load |
|---|---|---|
| 8 | injector, low side | 12 ohm, inductive, 1.2 A at 14 V |
| 8 | relay/solenoid, low side | about 90 ohm, inductive |
| 8 | ignition, 5 V logic | light load, record dwell |
| 1 | throttle H-bridge | about 2.5 ohm, inductive, 5.6 A stalled |

Injector loads must store enough energy that the turn-off kick reaches the ECU's own clamp (40 to 70 V) and stays there at least 100 µs. For each of the 16 low-side channels we need on-current to 5 %, clamp voltage to 5 %, and on/off times, to 5 µs, relative to the tooth reference.

**Sensors simulated**

- 12 voltages, 0-5 V, scaled from the ECU's own 5 V sensor supply. Two follow the throttle stand-in within 5 ms.
- 4 thermistor substitutes, 100 ohm to 50 kohm, 2 %.

Voltages must be within 10 mV measured at the ECU, against the ECU's sensor ground. That ground can sit up to 0.5 V from our load return when injectors fire. The PC's earth must not become another return path.

**Power and heat**

One 14 V bench supply, 8 to 16 V, 20 A, feeds the loads and, through us, the ECU (up to 7 A with its throttle drive), whose supply we must be able to switch off. Tests run injectors at 25 % duty, but a stuck-on output is our commonest fault. Eight stuck injectors is about 130 W. Bulk resistors will therefore sit on a finned plate beside the board; inductor location is yours. Any stuck load must be survived or cut off without the PC.

Board up to 250 x 200 mm. ECU harness on one side, supply and load plate on the opposite side, USB at the front. Peak-and-hold injectors and CAN are out of scope.
