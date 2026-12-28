# Laser projector player card that goes dark when the beam stops moving

This is the box between a show PC and a laser projector. The PC works out the picture, the box turns it into signals, and the projector at the far end of a long cable steers the mirrors. The one I use now stutters when the PC is busy, and once it froze with the beam lit and parked on one spot of the back wall. I don't want to rely on software to notice that.

**In:** wired 100 Mbit Ethernet. The PC streams frames of points, each one a position plus colours, at up to 100,000 a second. I want a point out of the projector connector within 5 ms of the packet arriving. If the PC falls behind, repeat the last complete frame. Playback should run in a small FPGA with free tools.

**Out:** the usual ILDA DB-25, female on our side, standard pinout. X and Y are balanced, each leg swinging 5 V either side of ground in opposite directions, 16-bit. Red, green, blue, deep blue, yellow and the intensity line are balanced too, 0 to 5 V between the legs, and 12 bits is plenty. Everything belonging to one point changes together, within 1 µs. Cables are 5 to 30 m of multicore, and at the far end a move of a tenth of the picture should be settled to 0.01 % of full size within 5 µs. On a 60 degree throw the eye picks up steps, buzz and wobble. People plug these cables in live and sometimes into the wrong thing, so any output has to survive a short to ground, and 25 V either way on any pin.

**The cutoff.** This has to be its own hardware, still working with the FPGA hung or unloaded, and it should watch the position voltages actually leaving the box. If the beam has moved less than about 0.5 % of full width in both directions for 1 ms, kill all colours and intensity within another 0.1 ms and drop the shutter line. After a trip with the beam lit, it stays dark until I press a button or re-arm from the PC. A beam parked in the dark isn't a fault, but it can't light until it is moving again.

No false trips either. Corners are held for up to 0.3 ms, and the smallest thing I draw is a circle a tenth of full width, 50 times a second. A line that is purely up-down or purely side-to-side is a normal picture.

With the box off, starting up or losing power, colours sit at zero and the shutter line is closed, with no blip on the way. The projector's interlock loop runs through the box, broken by an emergency-stop plug with a normally closed contact. Don't feed anything into that loop.

Power is a 12 V, 2 A plug-in supply. The PC, supply and projector are often on different mains circuits, so expect hum between grounds.

It goes in a 160 x 100 mm slide-in aluminium case: DB-25 and emergency stop at one end, network, USB (setup only) and power at the other, and the re-arm button with lamps for link, playing and tripped.

This is an extra safeguard under a trained operator, not a certified safety system, and I won't be scanning audiences with it. The converters, supplies and how you sense motion are yours to choose.
