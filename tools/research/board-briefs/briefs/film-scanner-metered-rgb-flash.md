# Red, green and blue flash unit for a film scanner, metered by light

The film in our scanner never stops. We put 16 mm and 35 mm reels through it for a local archive, and a black-and-white global-shutter camera takes three pictures of every passing frame, one lit red, one green, one blue, and the computer lines them up into a colour picture. The light has to freeze the film each time, and each flash has to be exactly as bright as the last one of its colour. If it isn't, the scan flickers.

Up to now we've set flash time and hoped. That doesn't work: the LEDs dim and change as they warm, each colour by a different amount. So we want the flash to end when enough light has been delivered, measured by a photodiode, the way an old thyristor flashgun did it.

**The light.** Our LEDs sit on a separate metal plate on the side of a white-painted ball that mixes the light. There are three strings, one per colour, rated for this kind of pulsing. At 10 A a red string drops about 11 V and the green and blue ones up to 16 V. Each string has its own pair of leads, about 150 mm long. Current should be settable per colour from 2 to 10 A. It needn't be precise, but it should be up and steady within 1 µs and look the same from flash to flash.

**How long.** Usually 20 to 30 µs. With 16 mm at 24 frames a second the film moves 5.5 µm in 30 µs, which is about one pixel for us. For very dark prints we slow right down to a couple of frames a second and use flashes up to 200 µs. At full speed that is 72 flashes a second, one colour at a time, never two together.

**How even.** Over a whole reel, the metered light in any one colour should repeat within 0.5 % from flash to flash. On a 20 µs flash that is only 100 ns worth of light, so a shut-off that is slow is all right, but one that is slow by a different amount each time is not. The amount of light is set separately for each colour over a 10 to 1 range, topping out at 200 µs and 10 A.

**Where the photodiode goes.** It has to be on this board. The board bolts flat against the ball and looks in through a hole in the wall, so the photodiode faces the ball and everything else taller than 2 mm goes on the other side. An ordinary silicon type about the size of a BPW34 will do. Assume up to 1 mA at the brightest red and about a third of that for blue. This is what worries us most: a circuit adding up a few billionths of a coulomb, a few centimetres from 10 A being switched on and off. Stray pickup looks just like light. The room isn't perfectly dark either, so whatever is there before the flash shouldn't be counted.

**Triggers.** The sprocket sensor gives one pulse per frame, 5 to 24 V. From that the board tells the camera to take its three pictures, evenly spread through the frame, and fires each colour once the camera's own "exposing" output says the shutter is open. Flash start should follow that signal with less than 2 µs of wander. The camera and sprocket lines run 3 m next to motor cables, so keep them electrically separate from the rest, both directions, 5 to 24 V.

**Power.** A 24 V, 1 A plug-in supply. It can't deliver 10 A, so the flash has to come out of a store on the board that refills in between. The supply must not see big gulps at flash time, because the camera shares it, and plugging it in live shouldn't spit or trip it. The average power is tiny, but during the flash whatever controls the current has to take the voltage the LEDs don't use, at 10 A.

**If something goes wrong.** If the photodiode is blocked, or a wire comes off, the metering would wait for ever and cook the LEDs. So there has to be a separate limit, not in software, that ends any flash at 250 µs, and nothing should be able to fire flashes faster than about 100 a second. LEDs stay off during power-up and reprogramming.

A small microcontroller can run the sequence and talk to the scanner's PC over USB. We'd like it to report, for every flash, the metered light and how long it took, and to say so when one hit the time limit.

The ball has a flat 100 x 80 mm face for the board, with the hole in the middle and a screw at each corner. LED leads leave on one short edge, and triggers, USB and power on the opposite one. Indoors, 15 to 35 °C.

The choice of current control, metering circuit and storage is yours.
