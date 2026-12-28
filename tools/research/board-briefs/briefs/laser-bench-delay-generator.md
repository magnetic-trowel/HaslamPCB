# Four-output delay generator for pulsed laser benches

A pulsed laser bench needs one box that fires the flash lamp, Q-switch, camera gate and scope in the right order. Our shared facility has six such benches, all booked. Commercial units cost about 5000 dollars, and when one fails a bench is down for weeks. I want a board we can build, keep spares of, and swap in ten minutes.

**Function.** One trigger in, four pulses out. Each output has its own delay, 0 to 1 s after the trigger, and its own width, 20 ns to 1 s. Delay steps of 250 ps or finer. The trigger is external, an internal rate up to 10 kHz, or a button for single shots.

**Timing.** For delays up to 1 ms I need 200 ps rms or better from the external trigger edge to any output. Our triggers come from other lasers and ignore your clock; our first attempt, a plain 100 MHz counter, smeared everything over 10 ns. The fixed delay through the box must stay under 200 ns. At one second, 10 ns rms is acceptable. Outputs set to the same delay should agree within 500 ps after calibration, warm or cold.

**Outputs.** Four BNCs, 4 to 5 V pulses, edges under 3 ns, no ringing that triggers twice. Flash lamp, Q-switch and scope inputs are 50 ohm. The camera gate is high impedance and is damaged above 5.5 V. A source-matched driver that gives 5 V into 50 ohm gives 10 V into an open input, and we have already bought one camera that way. Every output must be usable with either kind of load, with any setting obvious from the front. Cables are 2 to 10 m. Any output may be shorted indefinitely.

**Trigger input.** BNC, 50 ohm or high impedance, either edge, adjustable threshold from 0.2 to 3 V. It must survive 15 V: pulses when set to 50 ohm, continuously when high impedance.

**When things go wrong.** I will judge it on this.

- A stray pulse can fire a lamp. All outputs stay low during power-up, power loss, reset, configuration and any firmware crash.
- The bench interlock supplies 24 V while it is safe to run. When that goes, all outputs are blocked in hardware within 10 µs, whatever the software thinks. The lasers keep their own safety circuits.
- Discharging the lamp dumps hundreds of amps a metre away. On the old box that crashed USB and sometimes caused a false trigger. This one must keep running with the PC disconnected or misbehaving, and the PC's ground must not become part of the laser's.
- Lights show armed, triggered, inhibited and fault. A trigger that arrives mid-cycle is ignored and counted.

**Practicalities.** 12 V DC brick, up to 2 A. Settings over USB, remembered through a power cut. 1U rack box, 15 to 35 °C, BNCs along the front edge, power, USB and interlock at the rear. Up to 200 x 150 mm.

Each driver switches 100 mA in a couple of nanoseconds. If one output firing shifts the timing of the next by even half a nanosecond, we will see it. Think hardest there.

How you deal with the trigger's arrival time, make the fine delay and drive the cables is up to you. Use parts in normal stock; waiting on a rare chip defeats the purpose. Six layers at most.
