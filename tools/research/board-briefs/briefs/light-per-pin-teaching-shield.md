# A teaching shield that shows what every Uno pin is doing

Fourteen-year-olds can't see voltage. When a sketch does nothing, half the class rewires the breadboard and the other half rewrites the code, and neither knows which was wrong. I'd like a shield that sits between an Arduino Uno R3 and whatever is plugged in above, with a light for each digital pin, 0 to 13, next to its label.

It must watch without touching. If I add an ordinary LED to a pin it steals milliamps, and an input on the internal pull-up, which can be as weak as 50k, stops reading properly. This shield may load a pin by no more than 2 µA. An unconnected input should still wander about in the serial monitor, because that is a lesson in itself. Its light may do as it likes, but the shield must not push the pin either way. Serial uploads and 400 kHz I2C have to work as if it weren't there.

Some things happen too fast to see. A single 1 µs pulse, high or low, should give a visible blink. However, `analogWrite` fading, at 490 or 980 pulses a second, must still look like a fade and not be stretched into a solid light. I don't mind how you square those two. A second colour would be fine.

I'd also like a ten-step bar that shows 0 to 5 V and can be moved to any of A0 to A5, by jumper or switch, with the same light touch on the pin.

Power comes from the Uno's 5 V pin, usually from a school laptop's USB port, so please stay under 100 mA with everything lit.

It is a normal Uno shield with pass-through headers, including the ICSP one, since our Ethernet shield goes on top. The lights need to be visible at the edges when it does, so the board may stick out a little past the Uno beside the headers. The reset button must be reachable. Nothing underneath may touch the USB socket. We need thirty, factory assembled apart from the headers, so cheap parts matter more than elegant ones.
