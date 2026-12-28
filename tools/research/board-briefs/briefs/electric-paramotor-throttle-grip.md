# Throttle grip electronics for an electric paramotor

The grip on my electric paramotor trusts one potentiometer with my neck. I want one that doesn't.

The new grip hangs on a 1.5 m cable carrying 9 to 16 V (budget 3 W) and CAN at 500 kbit/s. A harness box isolates both from the 100 V pack. The grip is one end of the bus. It must survive any cable wire breaking or shorting to its neighbour.

The trigger, which I print and can build things into, swings 25 mm past one long edge of the board. It is measured twice and sent 50 times a second. The measurements must share no sensor, reference or supply whose failure could read as more throttle. A magnetic glove clip must not fool both alike. If they disagree by over 3 % of travel, the lower wins; if that persists, demand ramps to zero over a second. The motor controller does the same when frames stop for 200 ms, so a hung processor must fall silent, not repeat its last value.

I also need a sunlight-readable display, two glove-friendly buttons, buzzer, vibration motor, and barometric height above take-off, resolving 1 m. The grip is sealed except for one membrane vent; squeezing or warming it must not look like climbing.

My code runs on an ESP32-S3. The cavity is 30 x 110 mm, rounded at the thumb end, cable at the bottom.
