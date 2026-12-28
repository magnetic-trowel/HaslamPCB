# 37-channel coil driver for a home-made deformable mirror

A deformable mirror is a thin glass disc with 37 small magnets glued to the back, and a hand-wound coil behind each magnet. I'm building one. Push current through a coil and that bit of glass moves out; reverse it and it moves in. I look at the result in an interferometer on my bench. With one coil on a lab supply it works beautifully. Now I need all 37 running at once.

What I need is 37 separate currents, each settable anywhere from -150 mA to +150 mA, sent from a PC over USB. The coils came out at about 8 ohms and 1 mH, give or take 10 %. Neither end of any coil is connected to anything else yet, so you can wire them however suits you.

It has to be current, not voltage. The copper warms up and its resistance drifts by several percent, and the mirror would drift with it.

Here's how good I think it needs to be. Full current moves the surface about 5 µm, so 30 µA is about a nanometre.

- Setting steps of 10 µA or finer.
- Noise below 15 µA rms from DC to 1 kHz, on every channel.
- Drift under 100 µA over an hour once it has warmed up.
- When one coil swings from full negative to full positive, no other coil should shift by more than 30 µA once things settle.
- Absolute accuracy matters much less. I calibrate each actuator optically, so 1 % is fine as long as it stays put.

The crosstalk line is the one that worries me. Neighbouring actuators fight each other, and most useful shapes come from small differences between big currents. Several amps could be moving around the board while each channel is trying to hold still to a few parts in ten thousand, and all of them share the same supplies and the same ground.

The PC sends a complete set of 37 values a thousand times a second. I'd like them all to take effect together, within 20 µs of each other, and to have settled before the next set arrives. That's under 100 kB/s, so ordinary full-speed USB is plenty. There's a catch, though: when I drove a coil with a square wave, the mirror sang like a loudspeaker. The glass has resonances from a few hundred hertz up. So the outputs should glide between sets rather than jump, and I don't mind whether that's done in the firmware, the hardware or both.

If the PC stops talking for 100 ms, all currents should ramp to zero. Same at power-up: no kick while the processor boots, because the magnets are only held on with glue. It would also be good to know if a coil is open or shorted, and to read back roughly what each channel is delivering.

Heat is the other thing. In normal use the currents are a mix of signs, about 60 mA rms per coil, and I'd like the board to give off less than 8 W doing that, coils not included. Every now and then I'll ask for something silly, up to all 37 at full current in the same direction, which is about 5.5 A. It needs to stand that for 10 seconds without misbehaving, and to protect itself if I leave it there. The board will be about 40 cm from the mirror, in a ventilated box under the bench, but there can't be a fan: vibration ruins the fringes, and so does warm air drifting up through the beam.

I can't decide between linear output stages and switching ones. Linear is quiet but hot. Switching is cool, but the ripple goes into a coil a few millimetres from a magnet, and 40 cm of ribbon cable makes a decent aerial. I'd lean linear, but that's your call, and so is how you generate the rails.

Power comes in from a 12 V, 4 A laptop-style brick. USB comes from a desktop PC that has its own earth, and I've had hum from that machine before.

Mechanically I'm easy. The coils need 74 wires, so please use ordinary ribbon or crimp connectors I can assemble at home, grouped along one long edge so the cables run straight to the mirror, with power and USB on the opposite edge. Label the channels in silkscreen, clearly. Anything up to 200 x 160 mm fits the box, and four layers is fine. Please leave me a few test points so I can put a meter on a channel without lifting the cable.

I'll write the firmware, in C, on whatever microcontroller you pick, as long as it has a normal debug header and isn't exotic. The wavefront sensing and all the maths happen on the PC.
