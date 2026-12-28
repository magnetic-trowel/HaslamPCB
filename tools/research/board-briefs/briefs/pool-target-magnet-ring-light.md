# Magnet-triggered ring light for underwater robot practice

A pool target for student robots. A ring of 16 colour LEDs glows red or green; when a robot holds a magnet at its centre for 0.5 s, the ring goes dark and the deck is told. We need twenty identical units. One round board replaces a stack of modules.

- Sealed 125 mm square plastic box, clear lid facing the robot. Board no larger than 100 mm across.
- 16 WS2812B LEDs, evenly spaced on a circle of about 60 mm, facing the lid.
- TLV493D magnetometer at the exact centre, same side. It must sit 5 to 13 mm behind the lid's outer face: nothing tall on that side.
- ESP32-C3 module (our code runs on it). Radio unused.
- One 30 m, four-core cable per unit from the deck: 24 V DC and RS-485, plugged in live.
- Load: one colour at full brightness, about 0.3 A at 5 V. A bad command for full white (about 1 A) must not reset the board.
- A temperature sensor that shuts the LEDs off if a box is left in the sun.

Main risk: the trigger level is 1.5 mT, from any direction, yet the sensor's zero can be off by 1 mT and drift by as much again as the box warms. Magnetised steel or ferrite nearby adds more. A unit that triggers itself, or never triggers, is useless.
