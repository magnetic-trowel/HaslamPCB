# Magnetic replacement for the worn pots on a gamepad thumbstick

Nearly every "drifting" gamepad stick that comes in for repair has a good frame and springs and two worn-out carbon tracks, so I'd rather replace the tracks than the stick. You can unclip the little potentiometers from the side of the frame. I want a tiny board to go in each one's place, reading a magnet glued to the end of the shaft, with nothing left to rub.

The sticks are the common Alps RKJXV pattern: two 10 k pots at right angles, each with three pins in a row 2.54 mm apart, turning 23° either way. My board has to stand against the side of the frame and solder into those same three holes. There's about 3 mm between frame and shell, of which the magnet, a 4 mm disc magnetised across its diameter, takes 1 mm. No wider than 11 mm, no taller than 10 mm.

The three pins are all I get: output in the middle, supply and ground outside, swapped over between the two axes. The controller must believe it still has a pot, so the output is a fraction of whatever the supply happens to be: half at centre within 5 %, and about 10 % and 90 % at the ends. Supplies run from 1.7 V to 3.6 V depending on the pad.

The awkward bit is that many pads only power the stick in short bursts. Allow for a supply that's on for 250 µs in each millisecond and gets read at the end, so the output must be fully settled 150 µs after power arrives. Stay under 5 mA while on, because the pad's supply pin was meant to feed a resistor.

At rest the reading shouldn't wander more than 0.3 % of full travel. Moving the other axis, whose magnet is only about a centimetre away, shouldn't shift it by more than 1 %, and the rumble motors shouldn't show at all.

Please make it a snap-apart panel holding the two mirror-image boards for one stick. If gain or centre needs trimming, I'll do it once on a jig through test pads, but it must remember without power. No trimmer screws, and no soldering iron work beyond the three pins.
