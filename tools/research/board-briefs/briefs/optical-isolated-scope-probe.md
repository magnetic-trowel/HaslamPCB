# Isolated scope probe with a light link, all on one board

Hi,

The gate signals and shunt voltages I need to see in motor drives ride on the switching node. A differential probe shows me mostly the switching node. Proper fibre-isolated probes cost more than my car. I only need something honest up to 10 MHz.

**The idea**

One board in a plastic case. The hot half takes the signal and drives an infrared LED. The grounded half sits across a slot, receives the light and drives my scope. Because LEDs are nonlinear and drift, a second photodiode on the hot side watches the same LED and closes a loop around it. I've seen this approach work on a hobby build, so please keep it, but the optics, slot and layout are yours. No loose fibre: that build tried it and the gain moved whenever someone touched the fibre.

**What it must do**

- DC to 10 MHz at -3 dB, clean step, no more than 5 % overshoot
- Ranges of ±1 V, ±10 V and ±100 V, 1 MΩ input, and no damage if 100 V arrives on the ±1 V range
- Output ±1 V full scale on a BNC, into a 1 MΩ scope input through a metre of 50 ohm cable
- Noise under 3 mV rms at the output, over the full bandwidth
- After a self-calibration at the press of a button, gain within 2 % and offset within 10 mV, holding for half an hour. Ten seconds at most, without unplugging anything

**What it hangs on**

The hot side floats at up to 600 V peak and jumps by that much in about 20 ns. I will be holding the case, so treat the barrier as reinforced insulation for that voltage, and don't leave hot metal where a finger can reach it, the input connector included. Everything bridging the barrier, power included, should add up to less than 10 pF, otherwise the probe loads the node I'm measuring. With the input shorted, that edge should show less than 50 mV at the output and be gone within 200 ns.

**Power**

5 V from USB-C on the grounded side, 500 mA at most. The hot side can have an isolated supply or its own rechargeable cell. If it's a cell, I want four hours from it and no charging while the probe is on a live circuit.

**Where the hobby build got hurt**

- The receiving photodiode sat a few millimetres from the hot half. Microamps of photocurrent on one side, 30 kV/µs on the other. Even with shield cans and copper tape, fast transients still came through.
- Its calibration microcontroller trimmed the gain with PWM, and the edges turned up in the signal.
- Flexing the board shifted the light coupling, and so the gain. Think about mounting, and about what pulling on the input lead does.
- The LED turned off more slowly than it turned on, which became a DC error at high frequency.

**Yours to decide**

LED and photodiodes, how range selection and calibration cross the barrier, shielding, supplies, and the microcontroller. Up to 160 x 50 mm is comfortable in the hand. Four layers is fine. I'd like common parts, with shield cans I can solder myself.

I don't need a safety certificate, only a design that would deserve one.
