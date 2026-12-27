# Driver for a wall of old panel meters

We make small desk and wall pieces from second-hand moving-coil meters: tide height, office power use, queue length, whatever the buyer wants. Every batch is different, and we're tired of hand-picking resistors. We need one board that drives eight of them from the I2C port of whatever controller the project uses.

The meters range from delicate 50 µA movements to stubborn 10 mA ones, in any mix across the eight positions. Coil resistance can be as high as 5 kΩ, but none needs more than 0.3 V. In a typical set two are centre-zero, which need current in both directions, usually 500 µA each way. We'd like every position to accept either kind.

Whoever assembles the piece sets each channel's range with a link or a switch, then uses a trimmer to bring the needle exactly to the last mark. About 15% of adjustment either way covers the spread we see. Both must be reachable from the same face as the meter terminals, with everything wired up.

**What matters most**

- No needle may slam, ever. At power-up every meter gets zero current until the controller sends a value. For a centre-zero meter that means the middle, not one end. Pulling the plug mustn't cause a kick either.
- Whatever the software does, a correctly linked meter should never see more than about 1.3 times its full-scale current. Many of these can't be replaced.
- After trimming, hold within 1% of full scale from 10 to 35 °C. The weakest channel is 50 µA, and it shares a board and supply with channels drawing two hundred times as much. Moving a 10 mA needle must not twitch its neighbour.

The controller gives us 5 V, up to 200 mA and not especially clean, along with 3.3 V I2C on a cable of 30 cm or less. We sometimes need two boards on one bus. Meter leads are up to a metre long, on screw or spring terminals.

We'd rather not maintain firmware, so no microcontroller please. It fits behind a picture frame, so keep it under 15 mm tall.

How you get the two current directions, and how you cover that range without eight different circuits, is up to you.
