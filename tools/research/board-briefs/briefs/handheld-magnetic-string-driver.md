# Hand-held bow that keeps one guitar string ringing

You know those little magnetic things you hold over a guitar string and it sings until you take it away? I want to build my own, but my breadboard version either does nothing or howls, so I need your help with the board.

A sense coil hears the string, an amplifier shapes and levels the signal, and a drive coil pushes the string along. It all sits in one plastic case in my picking hand, with grooves that ride on the two neighbouring strings. There's no cable. Steel strings only.

What I'd call a success: from the open low E (82 Hz) to the 24th fret on the high E (about 1.3 kHz), any note starts from a light touch in a second or so and then holds steady. Mine was strong on the wound strings and nearly dead on the top two. A slide switch should choose between the normal note and a harmonic mode, where the string jumps up to an overtone. I think that's mostly flipping the drive polarity, but check me. I'd like a small thumbwheel for strength too, and a power switch with an LED I can see from above.

I'll wind both coils myself on plastic bobbins, 10 mm across and up to 18 mm tall with a magnet in the core, and they solder straight to the board, standing on its underside over the same string. Tell me what resistance or number of turns you want for each. My breadboard drive coil is about 8 ohms, only to suit a little speaker amp chip. Leave a way to swap the polarity of either coil.

Now the part that beat me. The drive coil's field at the sense coil is far bigger than anything the string produces, and there's room for only 35 mm between their centres. With enough gain to catch a weak string, the coils just talk to each other. Whatever levelling you use has to cope with that at full gain, on every string, and when I lift the thing off the guitar into open air it should go quiet rather than squeal. The timing of the push matters as well: the drive coil is an inductor, so the push slides later as the notes go up, and I suspect that is what killed my top strings.

Power is one ordinary 9 V block battery on a snap lead. I'd like 8 hours of playing from an alkaline, so call it 45 mA average while a note is being held, working properly down to a sagging 6.5 V. With the switch off it must draw nothing worth counting. Touching the battery on backwards shouldn't kill it. The battery current pulses with the note, so its leads make a magnetic field of their own right next to the sense coil.

A switching output stage would stretch the battery, but this lives a couple of centimetres from the guitar's own pickups. If any whine or hiss comes out of my amp, it has failed.

The inside of the case is 105 x 32 mm and 24 mm deep. The coils go at the front and the battery lies flat behind them, taking about 55 mm with its snap. The board can run over it. Controls go where my thumb falls, on top or at the sides. I hand-solder, so no hidden pads, and two layers please. No microcontroller unless it really earns its place.
