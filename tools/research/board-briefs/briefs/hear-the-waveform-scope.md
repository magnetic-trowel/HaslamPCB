# A scope I can listen to

A talking multimeter can't tell me whether a sine is clipped on one side or how long a pulse lasts. I repair electronics and I am blind, so I'd like a box that lets me trace a repeating waveform by hand. I turn a large pointer knob along a scale with raised marks, and a tone in my headphones goes up and down with the voltage at that point of the sweep. Sweep the knob slowly and I hear the shape. Stop and I'm parked on one point.

It takes the signal on a BNC, 1 megohm input so my ordinary scope probes work, DC coupled with an AC option. Three ranges are enough, with full height equal to ±0.4 V, ±4 V and ±40 V. Leaving it on the wrong range with 100 V applied must not hurt it. A second BNC takes an external logic-level trigger, and I need to be able to trigger from the signal itself with level and slope controls.

The sweep covers one turn of the knob and should be selectable from 1 microsecond up to 100 milliseconds. I only care about repeating signals, so you can take one sample per trigger and build the picture up that way. On the fastest sweep one percent of the scale is 10 ns, and that is the timing precision I'd like: the sampling instant shouldn't be blurrier than that or wander by more. Allow for 10 MHz of input bandwidth. Losing the first 100 ns after the trigger is acceptable.

At the slow end the difficulty turns around. The reading has to stay put for up to a quarter of a second between triggers, and if it sags in that time I hear a glide that isn't in the signal. What makes a sampler quick tends to make it leaky. Keep the sag below 0.5 % of full height.

The tone should run over four octaves, about 200 Hz to 3.2 kHz, with equal voltage steps giving equal musical steps. One percent of the height is then roughly half a semitone, so drift and noise should stay under that for an evening's work. For actual measurements I want a second knob with its own raised scale that sets a reference voltage, and a push button that switches the tone between signal and reference. When the two match I read the knob. 3 % would do. If there is no trigger I need to hear that plainly, not a stale tone that sounds like a flat line.

The tone generator and headphone driver share the box with a high-impedance input and a tiny held charge. If the tone gets into the sample, the instrument starts hearing itself, and I have no screen to spot it on.

Power is six AA cells, 20 hours on a set, so stay near 100 mA or below at 32 ohm headphone volume. Give me an audible low-battery sign. The headphone output must be limited so that a fault can't produce a painful blast. The headphones share the signal ground, so I will keep the box off live mains equipment.

All controls and connectors go on the front panel, with switches I can read by touch. The two pointer knobs carry 40 mm dials. No display, menus or touch buttons.

I don't mind whether it is done with analog circuits or with a processor and converters, provided it keeps up with the knob.
