# Uno shield between Grbl and three boxed stepper drives

My garage-sized CNC router works until the spindle starts. Then Grbl stops with a limit alarm although nothing has touched a switch. Everything is jumper wires pushed into an Arduino Uno, and I would like a proper shield instead.

**The machine.** An Uno R3 runs the standard Grbl 1.1 build, so the pins are already decided: step on D2 to D4, direction on D5 to D7, a shared enable on D8, and limits on D9, D10 and D12. Please keep to that map. The three stepper drives are separate TB6600-type boxes with their own motor supply.

**Drive side.** Each drive has opto-isolated step, direction and enable inputs that want 8 to 15 mA at 5 V. With all nine on, that is up to 135 mA, and the enable pin alone has to feed three of them. I don't want the processor pins doing this directly. Cables are about 1 m. Grbl sends 10 µs step pulses at up to 30 kHz, and they should reach the drives without being noticeably stretched or shortened. One pluggable terminal block per drive would make wiring much less error-prone.

While the Uno is resetting, being reprogrammed or unplugged from USB, its pins float. No drive may see a step during that time. On these drives, current in the enable input releases the motor, so a dead Uno leaves the motors holding, and I am happy with that.

**Limit side.** There is one loop per axis, with two normally closed switches in series on up to 5 m of cable. The loops run in the same cable chain as the motor leads, which is surely where the false alarms come from. I want them to work at 24 V with a few milliamps flowing, isolated from the Uno, so that a cut wire, a loose plug or a missing 24 V supply all look like a pressed switch. I can give the loops their own small 24 V plug-in supply, separate from the motor supply. It should survive being connected backwards.

Grbl reacts to the first edge it sees, so one spike is enough to stop a job. Heavy filtering is the obvious cure, but homing has to repeat within 0.02 mm. The final approach is slow, 25 mm/min, and the first pass is 1500 mm/min. A delay of up to 5 ms is acceptable if it is the same every time. The Uno should get one clean transition, not a slow ramp that chatters around its threshold.

A light for each limit loop would save a lot of crawling under the table. Inverting the limit signal in Grbl's settings is fine, but tell me which setting your board expects.

**Shape.** Standard Uno shield width and headers. It may run on past the end away from the USB socket if the terminals need the room. Remember the tall USB socket and power jack under one end: nothing carrying 24 V may touch the metal shell. I need to reach the terminals and the reset button with the shield fitted. The leftover pins, including the spindle output on D11 and the A0 to A5 row, should come out somewhere I can use them later, but I don't need any circuitry on them now.

The shield runs from the Uno's 5 V, which itself comes from a laptop's USB port. Two layers, please, and parts I can solder with a normal iron. How you buffer, filter and isolate is up to you.
