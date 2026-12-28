# Eight 24 V inputs that take whatever sensor is in the drawer

Every test rig I build is a one-off, and every one ends up with a mix of sensors: NPN and PNP proximity switches, two-wire ones, photoelectric heads, plain microswitches. Ready-made input boards accept one polarity, or have a jumper per group that is wrong the first time. I want one board where any of them goes into any position and simply works, with no jumpers and no setup in software.

Eight sensor positions, each the same three-pin pluggable terminal: 24 V, signal, 0 V. On the other side, eight 3.3 V logic signals go to my controller on a ribbon cable of 200 mm or less, along with 3.3 V and ground from the controller, which can spare 30 mA. The two sides are galvanically isolated. This is for noise and ground offsets, not mains, so 500 V is plenty.

**What counts as "on"**

A signal wire that is actively driven, up or down, is on. A wire that is floating or unplugged is off. Three-wire sensors do one or the other. A dry contact may be wired from signal to either rail, and so may a two-wire sensor. I don't need to be told which way it was driven. A sensor with a push-pull output won't work with this, and I accept that.

The two-wire types make this less trivial than it sounds. They live off the current through the input, so they still pass up to 1 mA when off. When on, they need at least 3 mA to stay healthy and drop up to 5 V themselves. Mine are the wide-range kind that work from 5 V up. The board has to tell those two states apart in both directions, over a 24 V supply that is good to 10%. An indicator that glows at 1 mA would be just as misleading as a false signal.

**Feeding the sensors**

The 24 V comes from a 2 A supply that also runs the rig's valves. Most sensors draw 20 to 30 mA, a few photoelectric ones 100 mA. Leads get pinched and one shorted lead must not blind the other seven, not even for the moment before its protection acts. It should recover without a replacement part once the short is gone. A signal wire shorted to either rail may only upset its own channel.

Don't assume the positions are balanced, either. All eight sensors may be PNP and on together, or all eight NPN, for hours. Whatever sits between the rails to make either polarity work has to hold its level and stay cool in both cases.

**The rest**

- Response under 0.5 ms each way. The fastest signal is a 200 Hz tooth counter. A few microseconds of glitch from a valve switching nearby must not come through as a pulse.
- One lamp per channel next to its connector, lit when on, working even when the controller is unplugged.
- Sensor leads are up to 5 m, in the same trunking as the valve wires.
- Reversed 24 V causes no damage.
- Open rig, 0 to 45 °C, no fan. M3 holes in the corners, sensors along one long edge, ribbon on the opposite one.

I'd like two layers and ordinary parts, no microcontroller. Whether the outputs are high or low when on doesn't matter to me, provided it is the same for all eight and printed on the board.
