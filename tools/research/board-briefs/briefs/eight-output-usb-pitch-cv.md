# Eight pitch voltages from USB, in tune

The old rack box that let my computer play my analogue synths has died, and that model is long gone.

It should show up as a class-compliant USB MIDI device and give eight pitch outputs on 3.5 mm mono jacks, 1 V per octave, 0 to 10 V. After one calibration I want every output within 1 cent of the right note across all ten octaves, which is 0.8 mV, and it must hold that in a studio that wanders between 18 and 28 °C. All eight should settle within a millisecond or so of the note arriving.

The old box went flat: each time I split an output to a second or third oscillator, the pitch dropped. Every synth input is around 100k, and I patch up to three on one output through up to 5 m of cable each. That shouldn't move the note or make the output unstable. I also mispatch things. An output plugged into another output, or into something sitting at ±12 V, has to survive until I notice.

Power comes from the USB port only. My laptop's ground whines in everything it touches, so the synth side must be isolated from the computer, and whatever makes the isolated supply mustn't put its own noise or warmth into the pitch.

No gates, no display, no knobs. Converter, processor and calibration method are up to you.
