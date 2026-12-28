# Two-channel cross-correlation phase-noise front end, 5 to 100 MHz

**Connections**

- DUT in: SMA, 50 ohm, +7 to +13 dBm, 5 to 100 MHz. Split on the board into two channels.
- Reference A and reference B in: one SMA each, 50 ohm, +10 dBm typical. Separate external crystal oscillators.
- Tune A and tune B out: SMA, 0 to 5 V, high-impedance load. Each steers its own reference, 1 to 50 Hz per volt.
- Data out: to a PC, USB 2.0 high speed or 100 Mbit Ethernet. PC ground must not reach the measuring circuits.
- Power: 18 V DC, 1 A maximum, from a linear bench supply.

**Function.** I build crystal oscillators that are quieter than my references. Each channel mixes the DUT against its own reference, holds the pair in quadrature with a slow phase lock, amplifies the mixer's baseband output and digitises it. The PC averages the cross-spectrum of the two, so noise private to one channel fades by 5 dB for every tenfold increase in averages. Noise the channels share never fades.

**Limits**

- Offsets from 1 Hz to 100 kHz.
- Single-channel floor of the electronics, references excluded: -165 dBc/Hz at 10 kHz offset, +10 dBm DUT.
- Same point after 10,000 averages: -180 dBc/Hz.
- 24-bit sampling, both channels simultaneous, 256 kS/s or more.
- Lock bandwidth selectable, about 0.1 to 10 Hz.

**The difficult part.** At a typical mixer slope of 0.3 V/rad, the second floor is about 0.4 nV/√Hz of common noise at the mixer output. Supplies, ground current and hum from a nearby transformer can all deliver that to both channels. Differences between the channels must not put the averaged result out by more than 0.5 dB anywhere up to 100 kHz.

Mixers also turn amplitude noise into baseband signal when they sit away from zero volts, so the lock has to hold each output within a few millivolts of zero.

I need to break the lock and record the beat note to calibrate mixer slope. It is hundreds of millivolts and must not clip unnoticed. Lock state, gain and bandwidth should be settable from the PC.

**Mechanical.** 160 x 100 mm, in a die-cast box. All SMAs on one short edge, data and power opposite.

**Not included.** References, PC software, box.
