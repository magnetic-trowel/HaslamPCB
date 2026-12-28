# Pattern bias supply for a two-diaphragm condenser mic

Job: small board inside a studio microphone body. Makes the polarising voltages for a dual-diaphragm capsule and sets the pickup pattern from a knob. Ten mics for our own studio, assembled by hand.

**Outputs**
- Front diaphragm: +60 V, fixed, within 2 V.
- Rear diaphragm: anywhere from -60 V to +60 V, continuous. Fully negative is figure-eight, zero is cardioid, fully positive is omni. Mark or detent at zero; rear must sit within 1 V of ground there.

**Input.** Phantom power, 48 V ±4 V at the mixer, reaching us through 3.4 kohm effective. The head amplifier (separate board, exists) takes 3 mA from the same node. This board gets 0.5 mA, no more. Head amp and bias together pull the node down about 12 V, so expect 32 to 40 V in normal use, more while things are starting. Outputs must not follow it.

**Load.** Practically none. Each diaphragm is about 70 pF and leaks a few nanoamps at worst. The joined backplates go straight to the amplifier's gate, held at 0 V through 1 Gohm.

**Why it is not trivial.** Any wobble on either output passes through the capsule as if it were sound. The mic delivers roughly 28 mV/Pa and we want 12 dBA self-noise, so the whole noise allowance is near 2 µV. Bias may contribute 0.5 µV A-weighted per output. Whatever oscillator makes the voltage lives a few centimetres from that gate, so its stray field counts as much as its ripple. No whistles, including from beating with a second mic on the same stand.

**Behaviour**
- Usable within 30 s of phantom on.
- Turning the knob: slow glide is fine, crackle or thump is not.
- Phantom hot-plugged or shorted: no damage to head amp or capsule.

**Fit.** 22 x 50 mm, 14 mm total height, knob shaft through the body wall at one short end. Head amp wires at the other. Must still work on a humid summer day; a film of flux or finger grease will show up as pattern drift.

**Open.** How the voltage is made, frequency, filtering, pot type. Not in scope: head amp, capsule, XLR wiring.
