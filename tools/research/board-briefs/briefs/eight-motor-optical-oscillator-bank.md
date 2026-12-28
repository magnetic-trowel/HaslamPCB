# Main board for an instrument that plays eight spinning discs

Hi,

Eight small brushless motors each spin a printed disc. Light bounces off the pattern, and that reflection is the sound. Spin faster, the note goes up. I have a mechanical prototype with hobby speed controllers and it sounds wonderful for about a second, then drifts, and the controllers whine through everything. I'd like you to do the real board.

## How it plays

Four notes at once, two motors per note, from MIDI. Both motors of a pair play the same key with a small adjustable detune.

Each disc has three printed rings with 8, 16 and 32 marks, giving a fundamental and two octaves above it. The rings are 5 mm wide, centred 20, 26 and 32 mm from the shaft, 8 marks innermost. The player mixes the rings, so all 24 need to be separate signals. The lowest note is E at 82.4 Hz and the highest E at 659 Hz, which on the 8-mark ring means 618 to 4,944 rpm.

- Held notes within 2 cents, which is about 0.12 % in speed, with no audible warble.
- An octave glide, up or down, in 100 ms, all eight motors together if the player asks.
- A finished note fades to silence while its motor keeps turning.

I want the sound to stay analogue from the light sensor to the output jack. Software may set levels, but please don't digitise the audio.

## Motors and optics

The motors are small 12 V outrunners, 28 mm across with three bare leads, seven pole pairs, around 650 rpm per volt, no Hall sensors. Allow 1 A peak each while gliding and about 0.2 A when steady. They mount on an aluminium plate and poke up through holes in your board, in two rows of four, 80 mm apart both ways. Disc and rotor together have an inertia of about 45 g cm². The 70 mm discs turn 3 mm above the board, pattern facing down, so the sensors look straight up at them and nothing under a disc may be taller than 2 mm.

## Connections

- MIDI in on a 5-pin DIN, and USB-C for MIDI and firmware
- Left and right line outputs on 6.35 mm jacks
- A ribbon connector to a front panel I'll do later: 16 pots, 12 buttons, 12 LEDs
- 12 V, 8 A from an external power brick

Jacks and power go along one long edge. The board can be about 340 x 190 mm.

## What worries me

The optical signals are a few microamps, and they sit right beside motor windings switching an amp. The winding currents alternate at about 70 to 580 Hz at these speeds, right among the notes, so no filter will take it out afterwards. With all motors spinning, I'd like motor noise at the output 60 dB below a single full note, whether or not a key is held. Stage lights shouldn't be heard either.

The other one is braking. When all eight glide down, the discs give their energy back, and the brick can't absorb it.

How you drive the motors, measure speed, light the discs and split the work between processors is up to you. Discs, panel and case are mine.
