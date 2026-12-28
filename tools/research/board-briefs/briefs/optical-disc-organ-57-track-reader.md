# Reader and mixer board for 1971 optical organ discs

Our school's electronics club has a box of discs for the Optigan, a home organ from 1971 that played recorded sounds off a spinning 12-inch sheet of clear film. The students have built a turntable, and now we need the board that reads the disc and lets a MIDI keyboard play it.

Each disc has 57 concentric soundtracks, one loop per turn of about two seconds. Playing a note just means letting that track through. So the board needs 57 light detectors under the disc, 57 amplifiers, 57 electronic gates and two mixes: the 37 melody tracks to one output, the 15 chords and 5 effects to the other. Any combination of notes may sound at once.

The tracks sit about 1.25 mm apart, so the reading line is roughly 70 mm long. For now assume even spacing with the chords and effects innermost; I'll confirm both under a microscope before you order boards. We will make a slit mask on photographic film that lies directly on the detectors, which means nothing else on that side near them can stand taller than they do. Through the slit, expect a few tenths of a microamp per track. The light bar is ours, on an arm above the disc, lighting a strip about 10 mm wide, but your board powers it: up to 12 V of LEDs at 300 mA. Any ripple in that current is heard on every note at once.

Sound quality is modest, 50 Hz to 6 kHz, but silence matters. The original was notorious for murmuring chords nobody had pressed. Light spilling to a neighbouring detector and signal leaking through 57 closed gates both add up. With no keys down I want the output at least 60 dB below a single played note. Notes should start and stop without a click, and tracks should match within 1 dB, trimmed once if necessary.

It takes standard 5-pin MIDI in and gives two line-level outputs on jacks. Power is a 15 V DC plug pack, 1 A. The turntable motor has its own supply. Choose any microcontroller the students can program over USB.

They will be probing this board, so label it. Room lights will be on.
