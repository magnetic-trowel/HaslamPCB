# A little jig for pairing up transistors

You asked what would save me the most time on the synth bench. It's this: something that tells me whether two transistors match, without a notebook and a calculator.

I buy small-signal transistors in bags of a hundred and sort them into pairs for ladder filters and oscillators. What counts is the difference in base-emitter voltage when both carry the same current, about 100 µA. One millivolt is a 4 % current error, which I can hear as a filter that leaks its control signal. Under half a millivolt is a keeper.

Two sockets, a part in each, and my multimeter on a pair of terminals showing the difference, with its sign. Scale it up so that 1 mV reads as 100 mV and any cheap meter will do. A green light comes on when the pair is inside 0.5 mV either way. It should not come on with a socket empty or a part in backwards.

I use both NPN and PNP, so a switch for that. Pinouts vary as well: a 2N3904 is emitter, base, collector, a BC547 is the other way round, and some Japanese types put the collector in the middle. I'd rather have extra socket positions than bend legs.

The catch is temperature. The voltage falls about 2 mV per degree, so a quarter of a degree between the two parts looks exactly like half a millivolt of mismatch. My fingers warm whichever I held longer, a draught cools one side, and anything on the board that runs warm leans on the nearer socket. I want the two parts to share their temperature well enough that the reading settles within two minutes.

My test for the jig itself is to swap the two parts over. The reading should flip its sign and keep its size to within 0.2 mV. If it doesn't, I'm measuring the jig. One trimmer is acceptable, a calibration ritual isn't.

It runs from a 9 V battery and should work until that is down to 7 V. There's a power switch, and I will forget it, so keep the drain to a few milliamps. Through-hole parts if you can, no processor. It should fit in one hand.
