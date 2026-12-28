# Pocket listener for compressed-air leaks

A hissing push-fit fitting is inaudible beside a running lathe, but it is loud around 40 kHz, where the lathe is fairly quiet. This is a torch-shaped receiver: point it along the pipework, hear the hiss shifted down into headphones, and watch a short LED bar peak as you close in. All analog, no firmware.

The ear is an ordinary 16 mm open-type 40 kHz piezo receiver. It looks like 2.4 nF, gives roughly 9 mV per pascal at resonance, and is only about 2.5 kHz wide, centred anywhere from 39 to 41 kHz depending on the sample. So I need a front-panel pitch knob that puts the hiss somewhere around 1 to 3 kHz, without the pitch wandering as the batteries sag.

Signals run from about 2 µV for a faint leak across the room to 20 mV with the nose on a bad one. Cover that 80 dB with a sensitivity control. The faint end should be limited by the transducer and first stage. The LED bar, five or more steps, should follow the received level, not the headphone volume.

Headphones are 32 ohm stereo on a 3.5 mm jack, both ears fed the same, worn under ear defenders. A milliwatt per ear is plenty. A dropped spanner must not produce more, however the knobs are set.

Two AA cells, alkaline or NiMH, used down to 1.8 V for the pair, and at least 30 hours of listening.

The hard part is some 100 dB of gain between one end of a narrow board and the other. Any oscillator that reaches the input eats headroom or becomes a permanent tone. If you use a boost converter, its ripple or some product of it with the frequency shifting can land squarely in the audio band. Headphone and LED currents come from the same tired cells and can make the chain motorboat. With the nose covered I want faint, featureless noise on fresh cells and flat ones.

The board slides into a plastic tube: 28 mm wide at most, up to 130 mm long, transducer on the nose end, headphone jack at the tail, controls and LEDs along the top face. The cells sit in a clip-on grip underneath, on wires. Two layers.
