# Drive electronics for a 48-coil ferrofluid display tile

In this wall display, drops of black ferrofluid are held against a glass panel by electromagnets. Each magnet is one pixel. The display is assembled from tiles of 48 coils, 12 across and 4 down on a 20 mm grid, and we need the board that sits directly behind the coils of one tile and drives them all.

The physics sets one awkward rule. If the current in a coil collapses for even a millisecond, the drop starts to fall and does not come back. Scanning the coils in rows is therefore out. Every coil needs its own continuous drive, and a new picture, a late message or a missing one must never cause a dip in coils that are not changing.

**The coils.** Each is about 36 ohms cold and 30 mH, with an iron core, and brings two short leads straight back to the board. Holding a drop takes up to 150 mA. Catching one as it passes takes about 230 mA for up to a second. All 48 may be holding at once, but we never catch on more than 12 in a tile together, and we would like the tile to enforce that itself.

Neighbouring magnets pull on each other's drops, so strength is graded for every picture. We want at least 64 steps between 50 and 230 mA, and coils set alike should agree within 3 %. Copper gains roughly 20 % resistance between a cold coil and one that has been holding all evening, and in our first prototype the images sagged as the wall warmed up. Setting a fixed duty cycle is not good enough. How you know the current in 48 channels at a sensible cost is up to you.

**Power and data.** Each tile gets its own feed from a 12 V rail in the frame, 11.4 to 12.6 V at the connector. Commands arrive over a cable of up to 5 m from a controller and pass from tile to tile through 30 cm jumpers, twelve tiles in a chain, with the whole wall refreshed 30 times a second. A tile should report its board temperature, and any open or shorted coil. One shorted coil must not take down the other 47. We will write the picture software; pick any microcontroller you like, provided it can be updated over the chain. We clear the wall before an update, so drops may fall then.

**Where it lives.** This is a gallery piece, viewed from a metre away in a quiet room. Coils that sing are unacceptable. The tiles butt together without gaps, so the board has to stay inside 238 x 78 mm, and nothing may stand more than 12 mm off its rear face or 2 mm off the coil side. Connectors to the frame and to neighbours go on the rear.

Heat is what worries us most. The coils give off some 50 W per tile right beside the board, and the air there reaches 60 °C with only slow convection behind. Our prototype used Darlington arrays, which added several watts of their own in the worst possible place. The drive should add under 3 W in all. Remember as well that the board lies in the stray field of 48 magnets, which any part with a magnetic core or a magnetic sensor will notice.
