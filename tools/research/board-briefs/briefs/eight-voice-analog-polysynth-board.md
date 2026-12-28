# Eight analog voices on one board, tuned by itself and fixable by me

When voice five goes sour halfway through a tour, the phone call comes to me: I do the service for a small synthesiser workshop. Our next model puts all eight voices on a single board, and I'd like it designed by someone who has thought about that phone call.

**What a voice is.** Two analog oscillators with triangle, sawtooth and variable pulse, each wave switched in or out by the panel, and a level per oscillator going into a four-pole low-pass filter with resonance up to self-oscillation, then a pair of VCAs for left and right. We have already settled on SSI2130 oscillators, SSI2140 filters and SSI2164 VCAs, and will send reels of those to the assembler ourselves. Everything around them is yours. Please don't substitute digital oscillators.

**What connects.**

- A front-panel computer, separate and already designed, on a 300 mm ribbon. It is SPI master at 3.3 V and does the keyboard, envelopes and modulation. It sends a fresh value for every control of every voice 2000 times a second. Reckon on ten controls per voice, so eighty in all, and about 4 Mbit/s before overhead.
- Power from an off-board linear supply on a 400 mm harness: +12 V and -12 V at 1 A each, +5 V at 1 A. I'd expect roughly half an amp on each 12 V rail for eight voices.
- Stereo mix out, balanced, about +4 dBu nominal, to jacks on the rear panel through a short harness.
- Eight individual voice outputs on an internal header, for service only.

**Tuning.** On power-up, and whenever the panel asks, the board measures all sixteen oscillators over eight octaves and all eight filters, and corrects them. The whole job must take under 20 seconds, with the outputs muted. Afterwards every note from 32 Hz to 4 kHz should be within 2 cents. Once warmed up for fifteen minutes it should stay within 3 cents for half an hour, provided the room stays within 2 °C. There should be no trimmers: on the old model every service visit ended with a screwdriver, and half of the faults I see are old trimmers.

The oscillator data gives a typical scale drift of 200 ppm per degree. Four octaves from the reference point that is already about a cent for each degree, before you add anything of your own. The board will burn some 12 to 15 W inside a closed case, and one edge sits nearer the power supply than the other. The chips' absolute temperature matters less to me than whether it keeps moving after tuning, and whether two oscillators in the same voice move together. Beating between them is what people hear first.

**Control voltages.** Eighty of them, and one converter each is more than we want to pay. If you share converters and hold the values between visits, remember where the refresh lands. At any sensible rate it falls inside the audio band, and anything that leaks or droops comes out as a whine or as vibrato. Pitch needs steps well under a cent; pan does not. With all voices gated off, noise on the mix output should be at least 80 dB below nominal level, with no audible tone from the refresh, the SPI bus or whatever logic you use. A slow filter sweep must not have audible steps. The last prototype had eight voice cards hanging on one unbuffered SPI cable, and it was both noisy and unreliable. Don't repeat that.

**Failures.** These are the things I care about:

- One dead voice must not take the others with it. A short on a voice's supply should leave seven playing, and the panel must be told which one failed.
- The board should find faults itself. If an oscillator won't tune or a filter won't oscillate, report the voice and the part of it that failed, and drop that voice from use.
- If the panel computer crashes or the ribbon falls out, mute within 100 ms. No howling through someone's PA. No thump at power-up or power-down either, whatever order the rails arrive in.
- Rails may come up in any order, or one may be missing, without killing the chips.
- All eight voices should be laid out the same way, clearly numbered, with labelled probe points along the signal path, so I can compare a bad voice with its neighbour. No parts on the underside: I replace things with the board screwed down.

**Size.** It mounts flat in the case, 400 x 240 mm at the most, 25 mm clear above. Ribbon and power enter along the rear edge with the audio. There is no fan and there won't be one.

Out of scope: panel, keyboard, MIDI, effects and the power supply. The microcontroller or logic on the board, the converters, the hold scheme and the reference are all yours to pick. We will build about forty.
