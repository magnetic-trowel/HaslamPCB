# Shaped-pulse driver for a fibre laser seed diode

Send a square pulse into a ytterbium fibre amplifier and its first few nanoseconds use up the stored gain, so what comes out is a spike with a feeble tail. Our student team's laser does this, and we can't buy a better seed driver. We want to draw the current pulse ourselves, starting low and climbing, until the amplified pulse comes out flat.

The diode is a Coherent CM97A1064, a 10-pin mini-butterfly part with its own cooler, thermistor and monitor photodiode, soldered to this board. It drops up to 2.5 V. We own two and can't afford a third.

What we need from the pulse:

- Peak current settable up to 1 A, with a shape made of steps no longer than 2 ns and at least 8 bits of real resolution
- Length from 5 to 500 ns, 20 to 500 kHz repetition, never more than 5 % duty (the diode's limit)
- Electrical rise time under 2.5 ns measured at the diode, overshoot under 5 % of the peak
- Pulse-to-pulse amplitude steady to 1 %
- An adjustable standing current of 0 to 40 mA between pulses, which is below threshold

At those edges the diode's own leads and the copper leading to them need volts of drive just to get the current moving, and whatever is left over rings in a load of an ohm or two. Please give us a way to see the actual diode current on a 50 ohm scope input.

Shapes come from a PC over USB. The board runs from its own clock or from an external 3.3 V trigger on SMA. One step of uncertainty on the external trigger is fine, but the board must also send out a 50 ohm sync pulse whose jitter against the light is under 100 ps rms.

The diode has to sit at 25 °C within 0.05 °C, in a room that goes from 15 to 35 °C. The cooler takes up to 1.5 A at 3 V, in either direction, and the thermistor is 10 k. If the cooler driver switches, its ripple must not show up in the pulse amplitude or the photodiode signal.

No current above 1.1 A may reach the diode at power-up, at power-down, while the logic is configuring, or if someone loads a silly shape. The duty limit has to hold whatever the software does. An external interlock loop (3 m of cable) must kill the current in hardware when opened, and stay off until reset.

The amplifier is a second hazard. If its pumps keep running while seed pulses stop, stored energy can let go by itself and destroy the fibre. So we want an isolated contact that lets the pump supply run only while the monitor photodiode sees real light pulses, dropping out within 100 µs of the last good one.

Power is a 12 V, 3 A desktop brick. The board bolts to an aluminium plate that takes the diode's heat, so nothing can sit under it, and the fibre needs a clear exit with 20 mm bend radius.

How the waveform is made is yours to choose, and so is whether the logic sits on the board or on a cheap FPGA module plugged into it. We have time for two rounds of boards at most, so test points and a dummy load to try before risking a diode matter more than small size.
