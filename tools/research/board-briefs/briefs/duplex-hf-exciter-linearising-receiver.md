# HF exciter and receiver that can listen to its own amplifier

We need the radio core for a home-built amateur station: one board that digitises 1.8 to 54 MHz straight from the antenna, generates the transmit signal the same way, and exchanges both with a PC over Ethernet. What sets it apart from the kits our users already own is a second receive path that watches the output of an external power amplifier, so the PC can predistort the transmit signal and cancel the amplifier's distortion.

**Signal ports, all 50 ohm coax**

| Port | What we need |
|---|---|
| Receive | 1.8–54 MHz, 16-bit converter. Noise floor of -130 dBm or better in 500 Hz with the preamp on; preamp and attenuation under software control |
| Transmit | 14-bit converter, 100 mW peak envelope power, two-tone products at least 45 dB below either tone before any correction |
| Feedback | Sample from an external coupler, anywhere from -10 to +20 dBm at full power, set to a usable level by software in steps of about 1 dB. Must survive 1 W indefinitely |
| Reference | 10 MHz in, 0 to +10 dBm, optional; the board runs on its own oscillator without it |

All converters run from one clock at or near 122.88 MHz. FM broadcast at 88–108 MHz then folds right back into the shortwave bands, and several customers live near a transmitter. Images leaving the transmit port need the same care. The clock must not limit hearing a weak station 10 kHz from one 110 dB stronger.

Everything runs at once. While transmitting, the main receiver, the feedback receiver and the exact samples sent to the transmit converter must all reach the PC time-aligned. Plan for four 24-bit I/Q streams at 384 kS/s and one transmit stream, plus occasional full-rate bursts, over gigabit copper.

The feedback path is the hard part. On the low-cost radios people use today, enough transmit signal leaks across the board to look like feedback with nothing connected; the software then corrects against a mixture and makes the signal worse. We want to run the exciter at its full 100 mW, put a terminator on the feedback port, and see the feedback converter read at least 60 dB below its normal working level, with the path set for a 0 dBm sample, at 1.8 MHz and at 54 MHz. Leakage can travel through supplies, the shared clock, a shared converter package or the air. If one multi-channel converter meets the figure, use it.

Power is the station's 13.8 V supply, really 11 to 15 V, with a reversed lead sooner or later. Keep consumption under 15 W. There is no fan. Switching noise anywhere in 1.8–54 MHz shows up as a false station, so we will look for it with the antenna input terminated.

Other connections: an amplifier keying output (open-drain, 30 V, 100 mA) that never keys during power-up or FPGA loading, a Morse key input, and a debug header. The antenna port sees wire antennas, so expect static and nearby strikes, plus up to +20 dBm leaking through the station's antenna relay on transmit.

The extruded aluminium case takes a board 100 mm wide and up to 160 mm long: RF on one end panel, power, Ethernet and keying on the other. Converters, FPGA family, preamp, driver and any shielding are your choice; band filters and the power amplifier live elsewhere.
