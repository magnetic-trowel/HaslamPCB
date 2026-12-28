# Timed low-voltage supply for salt-pad metal marking

No two marks from our bench match. A knife maker and a small machine shop share it to put logos and serial numbers on finished stainless parts, using an old transformer box and counting aloud. Lay a stencil on the part, press on a felt pad wet with salt solution, and pass current. With the part positive, DC eats the metal away. With the current alternating, the mark turns black.

I want a board to replace that box.

- **Input:** a bought 24 V, 10 A supply, already isolated from the mains.
- **Output:** 3 to 18 V, adjustable, up to 8 A, on two 1.5 m leads to the pad and the part. Neither lead may be tied to earth or the case.
- **Modes:** etch (steady, part positive), darken (reversing at about 50 Hz), and etch followed by darken in one shot, each with its own dose.
- **Controls:** a foot pedal on 3 m of cable, voltage, dose, mode, and a small display. Letting go of the pedal always stops the shot.

Please end each shot on charge delivered rather than time, because a drying pad passes less current. The range is 1 to 100 coulombs, repeatable to 3 %. In darken mode, count the current in both directions; the net is zero. Add a time limit too, so a dried-out pad doesn't run for ever.

My worry is shorts. Several times daily somebody will touch the pad's metal block straight onto the work, in either polarity and sometimes halfway through a reversal. That must not hurt the electronics or leave an arc pit on a finished knife, so the limit has to act within microseconds, and whatever energy is stored at the output goes into that spot as well. A short should end the shot and show a message, not blow a fuse.

A busy hour is ten seconds on, ten seconds off at full current. No fan, because it would pull salt mist through the box, which is sealed aluminium, roughly 200 x 150 x 75 mm. The leads and pedal should enter on one side, away from the display, since hands here are always wet.

Processor, converter and output stage are yours.
