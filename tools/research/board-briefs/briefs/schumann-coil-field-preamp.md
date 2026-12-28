# Amplifier for a buried coil that listens to the Earth's 7.8 Hz hum

Lightning keeps a slow magnetic hum going round the planet, and I want to record it in the quiet field behind my well-drilling yard. It peaks near 7.8, 14, 20, 26 and 32 Hz. The coil is finished: 40,000 turns on a mu-metal bar, buried in plastic pipe. What I lack is the amplifier for the end of that pipe.

A friend measured the coil for me. It has 5,000 ohms of wire and about 200 henries, and it rings by itself near 250 Hz. On a good day the 7.8 Hz line gives about 0.2 microvolts. The weaker ones are a quarter of that.

**What I need**

- Even response from 5 to 35 Hz, within 1 dB, with a jumper for gain of 1,000 or 10,000.
- The amplifier's own hiss no worse than 15 nV per root hertz over that range, with my coil connected, not a shorted input.
- Mains hum taken out by at least 40 dB, holding if the mains wanders 0.3 Hz. Jumpers for 50 or 60 Hz. Its harmonics must not swamp the output either. I can see up to 5 millivolts of hum at the coil and it must not overload anything before it is removed.
- Output into 50 m of screened twisted pair to the shed, balanced, about 1 volt at most on each wire. A battery logger or a sound card is on the other end.

It runs on ordinary D cells, up to six, in a separate box a couple of metres off because their cans are steel. I want six months from a set, working until the cells are down to 1 volt each. No switching converters.

The coil can't tell the planet from the board beside it. Anything magnetic there, or battery current that changes with the signal, comes straight back in and can set it howling.

Coil and cable connections need to survive the jolt from nearby lightning. The board goes in 50 mm pipe: 40 mm wide at most, coil wires one end, cable the other. It's damp down there, -5 to 25 °C. No processor, no lights.
