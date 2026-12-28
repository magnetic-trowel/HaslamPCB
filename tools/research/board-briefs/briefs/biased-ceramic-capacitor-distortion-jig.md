# Test jig for ceramic capacitor distortion under DC bias

I'm fed up with guessing how bad a ceramic capacitor will be. A 10 µF X7R in 1206, with 400 mV RMS across it at 20 Hz and no bias, shows a third harmonic near -45 dBc on my bench. The estimate from published capacitance curves was about 20 dB too kind. Nobody publishes what happens at 12 V or 48 V of bias, so I want to measure it.

The board replaces a nest of clip leads and goes between the part and my USB audio analyser, which supplies the sine wave and has two input channels.

You clamp one surface-mount capacitor, 0603 to 1210, 1 to 10 µF, without soldering. The jig puts -50 to +50 V DC across it, set by a knob, and adds the test tone: 20 Hz to 20 kHz, up to 1 V RMS or 50 mA RMS, whichever comes first. The generator can't drive that current itself.

Connections, all BNC to the analyser:

- generator in, up to 2 V RMS
- voltage out: the true AC voltage across the capacitor, not across the capacitor plus whatever senses the current
- current out: capacitor current, switchable ranges to cover 50 µA to 50 mA
- residue out: either of those two, selected by a switch, with the fundamental nulled and what is left amplified

For the null I want at least 40 dB of rejection from 20 Hz to 2 kHz, adjusted in amplitude and phase. With a stable film capacitor it should hold for ten minutes untouched. Hand controls, no firmware please.

The jig has to be much better than what it measures. With that film capacitor wired in at the clamp and 400 mV on it, I'd like its own harmonics below -100 dBc from 20 Hz to 2 kHz at any bias setting. Whatever blocks the 50 V from the amplifiers carries the same signal current as the part under test, and at 20 Hz a 10 µF part is only 800 ohms.

Hum cost me the most evenings. The clamp is a high-impedance point fed through the bias network and the analyser's ground arrives through a computer. The board will live in a closed metal box with a lid over the clamp, but please don't rely on the box alone. Bias noise at the clamp should be under 10 µV RMS, 20 Hz to 20 kHz.

Power is a 12 V, 1 A plug-in supply. Assume it is a cheap, noisy switcher. Any converter on the board, including the one for the bias, must leave nothing in the audio band, and that includes beats between converters.

Things will go wrong at the clamp. Parts will be shorted, and someone will insert or pull one with the bias on. A charged 10 µF dumping 50 V must not hurt the amplifiers, and none of the BNCs may ever exceed 5 V. Switching the bias off should bring the clamp below 5 V within 2 seconds, with a light that stays on until it has.

The board can be up to 160 x 100 mm, clamp near the middle of the top face, BNCs along one long edge, 12 V at the opposite edge. Four layers if it helps. Clamp mechanics, topology and op-amps are up to you, as long as nothing needs matching by hand. Harmonic analysis stays in the analyser.
