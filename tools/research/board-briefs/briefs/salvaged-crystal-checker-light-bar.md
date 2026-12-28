# Go/no-go checker for a drawer full of old crystals

I have a few hundred crystals pulled from dead radios and computer boards, and no idea which still work. I'd like a little 9 V battery gadget: push one in, press a button, and a row of lights tells me whether it's lively, tired or dead. A BNC on the end feeds my frequency counter so I can see what it really is.

It should handle any fundamental-mode crystal from 1 to 30 MHz without a range switch. That's the awkward part. An old 1 MHz crystal can have several hundred ohms of loss and be reluctant to start. A tiny 25 MHz surface-mount one has maybe 50 ohms and is only rated for 100 µW, and I don't want the tester to be what kills it. So once a crystal is going, the drive should back off by itself to under that figure, and the lights should still tell a strong one from a weak one of similar frequency.

With nothing plugged in it must sit silent: no lights, nothing on the BNC. My breadboard version happily oscillated on its own wiring at about 40 MHz and passed every dead crystal in the drawer.

**Crystals.** A socket for the HC-49 sort with wire leads, and bare pads where I can press down a 5.0 x 3.2 or 3.2 x 2.5 mm can with a wooden peg. Most of mine are marked for a 20 pF load. If the tester looks roughly like that, a good crystal should read within 100 ppm of its label, which is all I need for sorting.

**Output.** At least 300 mV peak to peak into 50 ohms, one clean edge per cycle. Plugging in the counter or changing its cable shouldn't shift the reading or stop a weak crystal.

**Silkscreen.** Overtone crystals will show their fundamental, so a 27 MHz CB one reads about 9. Please print a reminder. Also "no watch crystals", since those can't take the drive.

No microcontroller, please. I like being able to follow the circuit with a scope. A battery should last at least ten hours of button-held time. Pocket sized, and I'm fine soldering 0805 and SOT-23.
