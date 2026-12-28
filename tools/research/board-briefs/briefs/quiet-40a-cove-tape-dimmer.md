# Five-channel 24 V tape dimmer, 40 A, quiet enough for a radio in the same room

Some of the houses where we install long LED coves belong to keen short-wave or medium-wave listeners. The dimmers we buy now either whistle, band on a phone camera, or raise the noise floor all over the house. We want our own board for a box we stock.

The load is RGB plus warm and cool white tape, common +24 V with five switched returns. Each colour draws up to 8 A, so 40 A and 960 W pass through with everything on. A cove can be 20 m long, with 1 to 2.5 mm² feeders running beside the tape to feed points every 5 m. Seen from the box, a run looks like roughly 10 µH in series with the LEDs, plus a very good antenna.

Power comes from a separate 24 V, 1 kW supply on 1.5 m of cable. It is adjustable, so allow 22 to 28 V. It sings if it sees the pulsed current, so its draw should be close to steady at every dimming level.

What we need from the light:

- PWM at about 20 kHz in normal use. It may drop at the very bottom of the range if that helps, but never below 2 kHz.
- Smooth fades from 0.1 % to full, no visible step and no channel popping on before the others. At 0.1 % the five channels should agree within 20 %, or the whites change colour as they fade out. A one-off calibration after installation is acceptable.

Those two requests fight the third one. One part in a thousand of a 20 kHz period is 50 ns, and any edge slow enough to be kind to a radio is longer than that. Long wiring also keeps short pulses from ever reaching full current. Slow edges also cost heat: at 8 A, every 100 ns per cycle spent in transition costs around 0.2 W in each channel. Reconcile it in hardware or with cleverer modulation, but tell us what you traded.

**Quiet** means it passes EN 55015 on both the supply and tape cables, and that an ordinary portable AM radio 3 m from the cove receives weak stations the same with the lights at 30 % as with them off.

**Heat.** The box is a closed aluminium extrusion, 110 mm wide, 200 mm long and 50 mm high inside, screwed in a cupboard that reaches 40 °C. No holes, no fan. It should not pass 60 °C outside, which leaves about 15 W for everything in it at 40 A. On a competitor's unit we opened, the blade fuses and pluggable terminals ran hotter than the transistors. The supply arrives on 10 mm² wire, and each channel needs room for two 2.5 mm² returns and matching +24 V wires, all entering at one end.

**Faults.** Tape gets cut live, soldered badly and screwed through. A short on one channel must shut off that channel alone, without harm, then retry or wait for power to be cycled. The wiring's stored energy comes back at every turn-off, 20,000 times a second. Survive reversed supply wires, and when the box gets too hot, dim all channels together.

**Control** is DMX512 in and through on RJ45, isolated from the 24 V, 16-bit levels, address set on the board. No Wi-Fi. Firmware is ours; pick any common microcontroller.

Heavier copper or four layers is acceptable.
