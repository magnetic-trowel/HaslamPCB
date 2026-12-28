# Eight-channel digital lock-in, 1 Hz to 100 kHz

Purpose: chopped-light measurements in a teaching optics lab. Replaces one shared rack instrument.

**Inputs.** Eight BNCs, sampled simultaneously. Each selectable in software: voltage, 1 V rms down to 1 mV full scale; or photodiode current, 10 µA down to 10 nA full scale. Nobody expects 100 kHz on the 10 nA range, but tell us what each range reaches. Voltage noise 10 nV/√Hz or better at 1 kHz on the lowest range. Cables come from eight different instruments, so their shields must not be tied hard together.

**Reference.** External input, TTL or sine, 1 Hz to 100 kHz. Internal reference with sine output, 1 V rms into 50 ohm. Phase match between channels: 0.1° at 100 kHz after calibration.

**Output.** Amplitude and phase for all eight, up to 1000 readings/s, over 100 Mbit Ethernet. Demodulate on the board.

**Power.** 12 V, 2 A desktop adapter, assumed noisy.

**Acceptance test.** Internal reference running at full output into its load, all inputs shorted, lowest voltage range. No channel may read more than 50 nV at 1 kHz or 500 nV at 100 kHz. Averaging does not help here: anything the board radiates at exactly the reference frequency, or aliases onto it, reads as signal.

**Mechanical.** Metal bench case. Signal inputs on the front; everything else at the rear.

Open: converters, processor or FPGA, analogue filtering, internal shielding. No front-panel display.
