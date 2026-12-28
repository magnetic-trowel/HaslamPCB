# ±60 V, 500 W supply for our half-bridge class-D speakers

Six old PA speakers have dead power supplies, and our student sound crew's first outdoor gig is in seven weeks. Each speaker needs one new supply board, with parts at around €60 per board at that quantity.

Each speaker already has a bought-in power-factor module giving 390 V DC, which can sag to 340 V when the generator struggles and reach 410 V. Your board turns that into:

- +60 V and -60 V, 250 W total long term, 500 W total, averaged over a bass cycle, for hits lasting up to half a second
- +15 V and -15 V, 200 mA each, for the preamp, quiet enough for line-level audio

Users touch the metal jacks, so this board is the safety barrier and needs reinforced insulation.

The part that worries us is deep bass. The amp is a half-bridge driving a 4 ohm woofer. While it pulls up to 14 A peak from one rail, it pushes current back into the other. We work that out as close to 2 A peak at 20 Hz, worst at about two-thirds of full swing, not at full volume. The amp trips off at 70 V. A normal supply that regulates the two rails as a pair, through rectifiers, sees nothing wrong while one climbs and the other sinks. Whatever the music does, down to 20 Hz, both rails must stay between 52 and 68 V. How you manage that is your call, but show us the sums.

The other complaint would be noise. Between songs the load drops to about 10 W, and a supply that starts bursting at audio rate will be heard through the horn.

There is no fan. We expect at least 93 % efficiency at 250 W, with the hot parts able to clamp to the aluminium rear panel. The old transformer bay allows 200 x 110 mm and 45 mm of height, inputs at one end and outputs at the other.

It must survive a shorted output, starting into empty capacitors, and one rail failing: if either rail leaves its limits for good, shut both down. We can wind a transformer if you specify it fully.
