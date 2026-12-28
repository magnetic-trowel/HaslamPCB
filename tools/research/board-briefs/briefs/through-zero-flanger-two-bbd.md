# Flanger pedal that goes through zero, with two bucket-brigade chips

This flanger has to make the two-tape-machines sound, and I want to build a run of them: one copy catches the other up, passes it, and everything hollows out for an instant as they cross. To get there the "dry" side has to be delayed too, so there are two delay lines. One sits still. The other sweeps from ahead of it to behind it.

The delay has to be analog. I have a good stock of 3207-type chips, the 1024-stage, 8-pin DIP, low-voltage sort, and I'll plug two into sockets myself. Their data sheet allows clocks from 10 to 200 kHz and I want to stay inside that, so call it 5 ms for the fixed line and roughly 2.6 to 10 ms for the moving one.

**Controls:** speed (one sweep in 20 seconds up to about 5 a second), depth, manual position, feedback, mix, and a switch that flips the polarity of one side so the crossing is either a full cancel or a full boost. With depth at zero, the manual knob should park it anywhere, including on the crossing, where a slow drift is fine. A footswitch takes it in and out without a thump, and with the power off the guitar must still get through.

**In and out:** ordinary mono quarter-inch jacks. It needs to be easy on a passive guitar pickup, so about 1 megohm in, and able to drive 6 m of lead plus the next pedal. A level switch or trim should cover 100 mV of guitar and 2 V peak of keyboard.

**Power:** a 9 V centre-negative pedal supply, usually one shared with five other pedals and not clean. Keep it under 100 mA. People will plug it in backwards, or grab an 18 V brick. It must survive that.

Here's what kills these. When the two delays match, the two clocks match. Near the crossing they are a few kilohertz apart, then a few hundred hertz, then nothing. If either clock gets into the other, or both get into the audio, you hear a whistle dive down and climb back up exactly where the music is supposed to disappear. The difference is in the hearing range from about 4.2 to 6.2 ms. The clock pins on these chips are a heavy load too, up to 700 pF each, two per chip, driven opposite ways. The clocks also mustn't lock together as they get close, because then the sweep sticks.

I'll be happy if:

- a 1 kHz tone drops at least 30 dB at the cancel as a slow sweep goes through it. Two of these chips can differ by several dB in level, so I expect to trim each pedal once on the bench
- the whistle is buried in the hiss with no input and feedback at half
- hiss, A-weighted, is at least 65 dB below a full-level signal, with response good to 10 kHz

The box is a diecast aluminium one, and the board can be up to 105 x 80 mm with the knobs mounted on it. Jacks and power go along the top edge, and I need to reach the trimmers with it running.

How you make the clocks and the sweep is up to you, and so is whether you compress and expand around the chips to beat the noise. Mono only, no presets, no MIDI.
