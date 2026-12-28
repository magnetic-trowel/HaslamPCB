# USB front end for listening to the ear's own distortion

A healthy inner ear, played two tones f1 and f2, makes a third at 2f1 - f2. We need the electronics that play the pair and record the ear canal, for a student hearing-screening research rig with one board order left in the budget. A laptop does the maths.

The probe is ours: two miniature 32 ohm earphones (about 100 dB SPL per milliwatt) and one two-wire electret capsule, around 10 mV/Pa, on 1.2 m of cable, a separate pair for each. Each earphone carries one tone, never both. The board supplies the capsule's bias.

We test with f2 at 2, 3, 4 and 5 kHz, f2/f1 near 1.22, at 65 and 55 dB SPL. The answer may be around 0 dB SPL, only 0.2 µV from the capsule, so we average for 10 to 20 seconds. We need:

- With the probe in a 2 ml plastic cavity instead of an ear, anything the electronics produce at 2f1 - f2 stays below -20 dB SPL equivalent. That is 85 dB under the louder tone.
- Electronics noise, referred to the microphone, below -20 dB SPL in a 1 Hz bandwidth from 1 to 6 kHz.
- Playback and capture stay sample-locked for the whole average, at 48 kHz and 24 bits or better.

Our breadboard passed everybody, including the plastic cavity. The two tones were mixing in a shared headphone amplifier and its supply, and the result lands exactly where a good ear answers. They should first meet as sound. Note that 65 dB SPL takes only about 3 mV at the earphone.

Power and data come from one USB port, full speed, preferably as a standard audio device. The probe touches a person, so everything on the probe side must be galvanically isolated from the laptop and its charger. The isolated supply and the 1 kHz USB frame rate can both intrude on our band.

Whatever the software does, even with a converter stuck at full scale, the earphones must not exceed 90 dB SPL. Do that in hardware.

This is supervised research with consenting adults, not a certified medical product. Processor, converters and isolation method are open. Four layers at most.
