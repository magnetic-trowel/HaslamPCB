# Stereo resistor-ladder DAC I can actually measure

You know precision analogue and I don't. I want a two-channel audio DAC made from ordinary shift registers switching resistor ladders. No DAC chip. Make it sign-magnitude, so quiet music never crosses the big mid-scale step.

A streamer feeds it I2S over a 15 cm ribbon: 3.3 V logic, 44.1 to 192 kHz, up to 24-bit words, with a 22.5792 or 24.576 MHz master clock and 3.3 V to run your input side. Its ground is filthy, so isolate it. Output is 2 V RMS at full scale on two RCA jacks. Power is a 12 V, 1 A DC brick.

Targets, once trimmed: distortion below 0.003 % at 1 kHz full scale, a -90 dBFS tone within 0.5 dB, and 100 dB between channels. No thumps at power-up, power-down or when the clock disappears.

I can only get 0.1 % thin-film resistors in quantity, and I won't hand-sort them. I'll measure each big step with a 6.5-digit meter and load corrections over a 3.3 V serial header, so the board needs somewhere to store them and logic to apply them.

Trimming can't fix everything. The registers' own resistance is part of the ladder, anything warm nearby skews one end of it, and bits that don't switch together make a glitch bigger than the music.

How many bits, how they're split, and what logic does the sums are yours.
