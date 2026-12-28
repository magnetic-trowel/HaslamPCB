# Something to replace the light bulb on my repair bench

A suspect amplifier or radio gets its first power-up here through a 100 W incandescent bulb in series with the mains: bright bulb, dead short; brief flash, probably fine. I'm down to my last few big bulbs, and LED lamps don't do the job.

I want a box that sits in the 230 V, 50 Hz lead (±10 %) between an IEC inlet and a socket. A knob sets the limit from 0.2 to 2 A RMS. Below that the unit under test should see nearly full mains; above it, voltage folds back smoothly, as with a bulb. Let short peaks through up to about three times the setting, otherwise a healthy rectifier supply never charges its capacitors. Some switch-mode supplies won't start on low voltage and just keep retrying. Tell me when that's happening.

Holding back 2 A linearly would mean over 400 W of heat, so I assume it has to chop the mains; how is up to you. I'd like it silent up to 0.5 A; a small fan above that is all right.

Three things worry me:

- Shorts. I will plug in something with a dead short, possibly at the mains peak, 360 V. Nothing in the box may fail, ten times running. After two seconds with the output held near zero volts it should disconnect and wait for a button.
- Big toroidal transformers. If the positive and negative half-cycles don't match, the leftover DC saturates the core, and a good amplifier looks faulty. Keep DC on the output below 200 mV. When the box cuts off, the transformer's stored energy also needs somewhere to go.
- Noise. I align AM receivers on the same bench. Aim for household conducted-emission limits.

Once a unit behaves, a bypass relay should connect it straight through for running up to 6 A, behind an ordinary fuse. If the electronics lose power or hang, the output goes off.

A display shows volts, amps and true watts, within 2 % above 20 W, in both modes.

This isn't an isolation transformer, so label it. The case is earthed metal, and everything I can touch, knob and display included, has to be safely insulated from the mains.
