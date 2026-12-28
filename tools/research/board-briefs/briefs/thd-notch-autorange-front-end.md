# Notch front end and test oscillator for amplifier distortion down to -130 dB

An ordinary USB audio interface has harmonics of its own near -100 dB, and the power amplifiers we measure with one are now better than that. I need an instrument that removes the fundamental before the interface sees it, amplifies what is left, and hands over a residue the interface can digitise without adding anything. It will sit on a lab bench beside the amplifier and its dummy load.

**Signal in.** 50 mV to 100 V rms, on shrouded 4 mm sockets, as a differential pair. Many of our amplifiers are bridged, so neither terminal may be assumed to be ground, and single-supply types put up to 40 V DC on both. Input impedance should be 100 kohm or so. The box selects its own range, and must survive 100 V rms arriving while it is on its most sensitive one. Unpowered, it should rest on the least sensitive.

**Notch.** Two frequencies, 1 kHz and 10 kHz. The source may be the internal oscillator or someone else's generator up to 1 % off nominal. I want the fundamental down by at least 60 dB within ten seconds, with no trimming by hand, and held there through a five-minute averaged FFT. Harmonics from the second to the fifth should pass within 0.5 dB, or with a fixed, known loss that software can correct. Residue gain of 0, 20 or 40 dB follows the notch.

**Oscillator.** The same two frequencies, 10 mV to 3 V rms, balanced and unbalanced. Harmonics below -130 dBc at 1 kHz and -120 dBc at 10 kHz, for outputs of 1 V and above.

**To the interface.** Two balanced line outputs, 2 V rms maximum: the residue, and a scaled copy of the unnotched input so levels can be referenced. Clamp both; an interface input should not die because a range change was late.

**Control and power.** A USB connection to the PC reports range, gain and notch state, accepts overrides, and sets the oscillator. A few front-panel LEDs show the same. The PC's ground must not join the measurement ground through this port. Supply is a floating 12 V, 1.5 A DC brick, probably a switching one; no mains wiring in the box.

The target for the measuring path, from input sockets to residue output, is residual distortion of -130 dBc at 1 kHz for inputs of 1 V and above. Below 1 V, I accept being limited by noise. For scale, with 3 V at the notch, -130 dBc is about one microvolt.

That figure is why this is difficult. Any part carrying the full fundamental is a candidate for generating the harmonic we are looking for: divider resistors that warm up or change value with voltage, capacitors, relay contacts, protection devices, and especially whatever element does the fine tuning. Our earlier attempt tuned beautifully and then measured its own tuning element. The high-voltage divider also has to be flat to 50 kHz. Finally, a thousandth of the fundamental creeping round the notch from the oscillator or the input wiring is enough to spoil the null, and it then meets 40 dB of gain.

Tuning method, notch topology, attenuator arrangement, op-amps and microcontroller are open. OPA1656-class amplifiers are the sort of performance I have in mind. Once a measurement starts, digital activity should be able to go quiet. The PC does the FFT; the box need not calculate distortion.
