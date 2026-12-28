# Stand-in for the dead PCM1702 converters in a Clavinova

My early-2000s Yamaha CVP-207 went silent on the keys while the AUX input still played. The cause was the two PCM1702U converters, one per channel: they had failed and were dragging the -5 V rail down to under a volt. The chip is long discontinued. The replacements I bought online were fakes.

I want a small module that solders onto the old 20-pin SOP pads (1.27 mm pitch) and pretends to be the chip, using a converter that is still made and in stock. Two identical modules, one per channel, and nothing else in the piano should change.

What the pads give me:

- Bit clock at 2.82 MHz, 64 clocks per sample at 44.1 kHz.
- A latch line that is really a 50 % word clock.
- One data line per channel: 20-bit two's complement, MSB first. The word fills the last 20 clocks of the high half and finishes as the latch falls. That is not I2S, and there is no master clock on the pads.
- +5 V and -5 V. Please stay under 40 mA from each rail per module, and assume both are noisy.
- Logic was meant for a 5 V chip with TTL thresholds, so accept 3.3 V or 5 V swings.

What the piano expects back is a current, not a voltage: ±1.2 mA into an op-amp's summing node, centred on zero. The most positive code pulls the most negative current. At digital zero there must be no DC left to upset the piano's amplifier. Silence should be silent, with 100 dB A-weighted signal-to-noise as my goal, and no bang at power-up or if the clocks stop.

Space is the fight. The module can overhang the old outline to about 24 x 20 mm, with nothing on the underside except what makes the joint and at most 5 mm of height on top. It has to go on with an ordinary iron and come off again. That puts the clock lines, and whatever converts the format, millimetres from an output where a 20-bit step is a few nanoamps.

If it needs firmware, give me pads to program it.
