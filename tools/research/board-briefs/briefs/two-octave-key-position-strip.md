# Hall sensor strip to give an old keybed velocity and polyphonic aftertouch

I have a decent full-size keybed with dead contacts, and I want to know where every key is all the time: velocity from the way down, then pressure per key from the last 2 to 3 mm where it squeezes into the felt.

The plan is a long strip under the key tails, one linear Hall sensor per key, and a 4 x 2 mm neodymium disc glued under each key. An octave is 164.5 mm, and at the tails the twelve keys are evenly spaced. Each magnet moves about 8 mm and stops 3 mm above its sensor.

One strip covers two octaves, C to B. Three strips butted end to end make 72 keys with no break in the spacing. The 73rd, the top C, needs a one-key extension that I can snap off the strips that don't want it.

All strips should be the same board, chained with short cables. Whichever one I plug into USB-C becomes the head, powers the rest and shows up as a MIDI device. Three strips have to run from an ordinary 500 mA port, so 150 mA each at most, and linear Hall sensors are thirsty.

What I'm after:

- every key read at least 1000 times a second, under 2 ms from key to USB
- 0.02 mm steps over the bottom 3 mm; 0.1 mm is fine near the top
- calibration per key, stored on the strip

What worries me: my hand-soldered trial was useless because the sensors all sat slightly differently. The field also falls off steeply, so near the top of the travel a neighbour's magnet going down looks like a good fraction of a millimetre of movement on my key. And with this many sensors on a thin board a third of a metre long, supply drop and bowing can both pass for finger pressure.

The board can be 25 mm front to back. A pressed key clears it by about 6 mm, and there's a wooden rail underneath to screw to, so nothing tall on the bottom. Wood moves with the seasons, so allow for that. Any microcontroller you like, as long as I can flash it over USB.
