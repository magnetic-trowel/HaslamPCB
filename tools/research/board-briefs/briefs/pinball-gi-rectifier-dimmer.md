# Flicker-free general illumination for 1990s Williams pinball machines

Williams WPC games from 1990 to 1995 have five dimmable strings of general illumination. Owners want LEDs, and with those the factory triac dimming shimmers and drops out. Also, the lamp connectors on the driver board char until plug and header weld together. I want a board that goes between transformer, original driver board and lamp wiring and cures both without cutting the harness.

**How the machine is wired.** The transformer sends 6.3 VAC up on five pairs of wires, all paralleled at the transformer. Each string has a 5 A slow-blow fuse on the feed side and a triac in its return. The far side of the AC is tied to the machine's ground. Lamps leave on two identical 11-pin 0.156 inch headers, one for playfield and one for backbox: triac side of strings 1 to 5 on pins 1, 2, 3, 5 and 6, fused side in the same order on 7 to 11, pin 4 the key. A 3-pin header feeds the coin door from string 5: fused side on 1, key 2, triac side 3.

**What I want instead.** Take the heavy AC directly, rectify it on your board, and drive the five strings with DC switched too fast to see. The game stays in charge. It sets brightness by how late in each half cycle it fires each triac, so your board has to read the five triac outputs and follow them, each string on its own, including fully off. The old driver board stays, fed with just enough AC for that job. A triac with next to nothing connected to it may not stay on, so give it something honest to work into.

**Loads.** All bulbs is the worst case, 5 A a string and 25 A total. All LEDs may be half an amp a string. Mixed strings are normal. A bulb must never get more heating than its rated 6.3 V gives. The transformer reads nearer 7 VAC lightly loaded, so expect 10 V peaks.

**Heat.** Ordinary bridge rectifiers would burn about 36 W at full load. There is no fan, and it is about 45 °C in the backbox. Keep the whole board under 12 W with everything full on. The game's own lamp plugs must fit. The AC inlet and the connections to the old board can be anything stout; I'll make up those leads.

**What will bite you**
- With one side of the AC grounded in the machine, the minus side of a bridge is not machine ground. Tie the two together anywhere, even through the sensing or a programming lead, and you've shorted the transformer.
- Smoothing 25 A properly takes a ridiculous amount of capacitance and makes the transformer current far spikier. The dimming must not beat against the 100 or 120 Hz ripple that is left.
- The lamp wires run two metres or so, bundled with the switch matrix. Hard switching edges in there turn into phantom switch hits.
- Screwdrivers slip. A shorted string should take out that string only.

I'd like a light per string and switches for "follow the game or stay full on" and a brightness cap for LED games. It powers itself from the same 6.3 VAC.

It has to fit in 200 x 120 mm on standoffs, no taller than 40 mm, with lamp plugs along one long edge. Connectors and fuses must be replaceable with an ordinary iron.
