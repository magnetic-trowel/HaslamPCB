# Hand-spun top that writes a message in the air

Requirements for the electronics of a toy top, ages eight and up. A child twirls it by a knob. A row of LEDs along one radius draws a line of text around the disc, and the text must stand still in the room while the top turns. When it falls over, it goes dark by itself.

**Shape.** A round board, 60 mm diameter, clipped inside a clear moulded shell with a soft rim. The knob is above the centre and the steel tip below it; both belong to the shell, on the board's axis. Board, parts and battery together: 8 mm high. The board is most of the flywheel. Our weighted dummies wobble visibly once the centre of mass is more than about 0.3 mm off the axis, and we won't glue on correction weights.

**Picture.** Eight LEDs in one colour, facing up, evenly spaced from near the rim inwards, readable in a normally lit room. A good twirl starts at about 1500 rpm, and we want a picture down to 600 rpm, roughly 25 seconds. Use 120 columns per turn, so a column lasts 333 microseconds at the start. Children twirl in either direction, and the text must read correctly either way. Eight stored messages, stepped with one small button.

**Heading.** Sense it from the Earth's magnetic field. The horizontal part can be as little as 15 microtesla, and the text should not wander by more than about 5 degrees. A steel battery can turns with the sensor and looks like a constant offset. The LED current does not: it pulses in step with the picture, so its field shifts the very signal we lock to. The tip and knob insert are also steel.

**Battery.** One replaceable cell or pair, behind a screwed cover, since swallowed button cells injure children. It must last 1000 spins spread over a year, including time asleep on a shelf. Small lithium coins sag badly under LED pulses; the display must not reset the processor. Spinning wakes it, with text showing within a second. No power switch.

Processor, sensor, cell and wake method are your choice. We need pads for factory programming, but no radio and no charging. Target two layers.
