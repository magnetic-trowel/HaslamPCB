# One GaN buck, laid out twice, for teaching

Hi,

For a power electronics lab class I need one board carrying two 48 V to 12 V, 5 A synchronous bucks with identical parts and settings. One has the best switching loop you can manage, the other a deliberately larger one, so students see what that costs.

**What they should see**

At 48 V and full load, the good side's switch node should peak below 60 V. The bad side should ring to about 75 V, never past 85 V even at 52 V in. Use 100 V GaN.

**Running it**

- Bench supply, 44 to 52 V, and electronic load, on banana sockets. Someone will reverse the supply.
- One PWM source with a frequency knob (300 kHz to 1 MHz) and a duty knob. Open loop is fine, but no setting may give more than 16 V out.
- A switch picks the active converter.
- Full load at 500 kHz without a fan; above that I'll add one.
- A shorted output must shut down, not smoke.

**Measuring it**

Edges last a couple of nanoseconds, so a probe with a ground clip shows ringing that isn't there. Both switch nodes need a proper, identical scope connection. Add meter terminals for input and output voltage and current on each converter. The efficiency gap will be small, so meter wiring must not hide it.

GaN parts, driver and PWM method are your choice. Include your estimate of both loop inductances.
