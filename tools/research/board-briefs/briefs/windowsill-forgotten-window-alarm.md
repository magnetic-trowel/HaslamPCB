# Windowsill alarm for a window left open

Half the "my heating can't keep up" calls we get in January turn out to be a bathroom window somebody opened for five minutes and forgot. I fit boilers, and I'd like to hand customers a gadget that stops it. It stands on the windowsill and beeps when the window has been open longer than five minutes.

It works by feeling the cold, with no magnet on the frame, no wires and no app. When a window opens in winter the air on the sill typically drops 2 °C in about three minutes. Heating turned down for the night does more like 1 °C in an hour, and that must not set it off. If the air starts warming again inside the five minutes, the window's been shut and it keeps quiet. It only has to work when it's at least 10 °C colder outside than in.

The awkward part is that it sits on stone that may be far colder than the room, next to its own battery and electronics. The sensor has to follow the air, settling in a minute or so, and not the sill or the rest of the board. I'd want it to see changes of 0.1 °C. Absolute accuracy doesn't matter. People will pick it up with warm hands and put it down again, and it should settle for a while before trusting itself.

One CR2032 has to last two winters and the summer between, left in place. That is roughly 15 microamps on average, everything counted. Those cells go weak in the cold and can't give much at once, so the beeper mustn't make it reset. It should be loud enough to hear from the next room with the door open. Give it one button to hush it, a small light that blinks now and then so people know it's alive, and a different chirp when the battery is going. If nobody comes, it should give up after ten minutes.

About matchbox size, low enough to sit behind a blind, in a printed case with vents. The battery door needs a screw, because of children. Any small processor will do, but leave me pads to program it. We'd make a couple of hundred.
