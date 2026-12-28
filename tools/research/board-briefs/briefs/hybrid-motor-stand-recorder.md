# Test stand data box, needed before our spring firing

Last year's hybrid motor firings were recorded on three hobby loggers with three clocks, and the thrust trace jumped each time a valve moved. For this year's student motors we want one board that does it all, valves included.

The box sits behind a blast wall, 20 m of cable from the motor. An existing 90 m Ethernet cable runs to the control room.

**Inputs**
- One 350 ohm load cell, 2 mV/V, six-wire, 10 V excitation. Full scale is only 20 mV and we want 10 µV, including while valves switch.
- Four pressure transducers, 5 V supply, 0.5 to 4.5 V out, 10 mA each. 0.5 % is plenty.
- Four type K thermocouples, 3 °C, 20 readings a second. Some are welded to the stand, which can sit a few volts away from our box ground.

Thrust and pressure must be sampled simultaneously at 10 kS/s per channel, usable to 3 kHz, to catch combustion instability. Valve commands and temperatures go in the same record, same clock.

**Outputs**
Six solenoid valves, 24 V, 1 A each, all possibly on together, on the same 20 m run. Every valve goes to its safe position when unpowered. Report any that is open or shorted; a burnt cable must not take the rest down.

The stop button sits in the control room, a normally closed loop on its own 90 m pair. Opening or cutting it must remove power from all six valves with no software involved. The valves must also drop if the control room goes silent for half a second or the processor hangs. Nothing turns back on without a deliberate reset. Recording carries on through any commanded stop or lost link.

Everything is streamed and also logged to microSD, so a lost link costs no data. Cards sometimes pause a quarter of a second mid-write; that mustn't leave a gap.

Power is a 24 V, 10 A supply that sags and spikes as valves switch.

The igniter has its own separate firing box and must not connect here, but its current pulse runs along the same stand.

Use pluggable screw terminals, sensors one side, valves the other. It lives in a sealed box outdoors, 0 to 40 °C. Budget: about $250 in parts.
