# Driver for sixteen muscle wires that feels how far each one has pulled

You know the paper-bird piece I've been building with nickel-titanium wire? It's lovely because it's silent, and maddening because I'm heating the wires blind. On a cold morning the wings barely lift. On a warm afternoon I cook a wire, it goes slack for good, and I spend an evening re-crimping. I'd like your help with a proper board.

There are sixteen wires, all 0.15 mm Flexinol, between 60 and 200 mm long. That works out at about 3 to 10 ohms each, and they want around 0.4 A of heating in still air. Call it 0.5 A maximum per wire, continuous equivalent, and all sixteen can be on together. The supply is a 12 V, 5 A brick. Straight 12 V across the shortest wire would be about 4 A, so whether you chop it or regulate the current, the brick and the wire both need to be happy with the result.

The clever part is that a wire's resistance shifts as it contracts, by something like 5 to 10 % over the whole stroke. I want the board to use the wire as its own position sensor: read each one at least 20 times a second while it is being heated, repeatable to 0.2 %. On a short wire that is about 6 milliohms. My crimps and connectors wander by more than that, and the leads are up to a metre long, so I'm willing to run four conductors to every wire if that's what it takes. Absolute accuracy matters much less than getting the same number tomorrow, when the board is warmer.

What worries me is the other fifteen channels. A reading has to happen in a short gap in one wire's heating while the rest are still switching amps on the same board. Don't solve that by stopping everything for long, because the thin wires start cooling and the movement goes jerky.

Resistance goes up one path and comes back down another, so turning it into position is my problem in software. I just need honest numbers, plus the current and supply voltage. I'd like to write that on an RP2040 or RP2350, with USB to my laptop for tuning. In the gallery it runs alone. A start contact from a push button about 5 m away is the only other input.

Please make it hard to ruin a wire. If my code crashes with a channel on, the heating has to stop by itself before the wire is hurt, and within a quarter of a second at the very latest. A shorted transistor shouldn't be able to roast a wire until someone smells it, either. I'd also like to know about a broken wire or a shorted lead, on that channel only, with the others carrying on.

It lives inside a wooden plinth with no fan, in rooms from 10 to 35 °C. The wires leave in groups of four towards the four wings, so pluggable connectors would save my sanity, and a mix-up between groups shouldn't break anything. Cooling takes a second or two per wire, so nothing here is fast. How you share the measuring between channels, and how you switch the heat, I'll leave to you.
