# In-line USB 3 booster for our six-metre camera cable

The USB 3 inspection camera on our student team's gantry robot sits 6 m of cable away from the PC, and it keeps dropping back to USB 2 or losing frames. We need ten small boards that go in the middle of the cable, four weeks from now. About 25 euros each, assembled, is fine.

There are no connectors on the board. We cut a cable and solder its two 3 m halves to opposite ends, then mould the lot in resin. It has to slide through the cable chain, so it can be 13 mm wide, 40 mm long and 5 mm thick at most, parts included. Students do the soldering, and the joints must not undo what the board gains.

What passes through:

- SuperSpeed at 5 Gbit/s, one pair each way. Each half of the cable loses about 6 dB at 2.5 GHz. Both directions need restoring; how is up to you.
- The USB 2 pair. We know 6 m is over the usual limit; just don't make it worse.
- 5 V and ground, up to 900 mA for the camera. The wires are thin enough that at full load the camera already sees only about 4.1 V, and it gives up at 4.0 V. So the board may take almost nothing on the way through, or it may lift the voltage again if that is worth the space and the noise.

The PC's port is good for 1.5 A in all. The board has to live off the same 5 V, which can be as low as 4.3 V mid-cable and jumps when the camera starts streaming.

My worry is that strong, freshly restored signals leave right beside weak ones arriving from 3 m away. If one leaks into the other, more boost only makes it worse. We want to try a few settings on the first boards before the resin goes on.

The robot also uses 2.4 GHz Wi-Fi, and USB 3 is known for drowning it, so the cable's screening must not have a hole in it where our board sits. People will plug this in live and zap it.

Mark the PC end clearly.
