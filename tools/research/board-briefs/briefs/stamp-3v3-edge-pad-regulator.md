# A 3.3 V supply the size of a stamp that solders flat

Every little board I make starts with the same chore: getting 3.3 V from whatever is on the bench. Linear regulators cook, and plug-in buck modules stand too tall for the slim boxes I like. I want a 12 x 12 mm tile with half-holes along its edges that I solder onto a simple two-layer board like any other component.

**What it does**

- In: 5 to 15 V. In practice a USB adapter, a 9 V or 12 V wall supply, or three lithium cells.
- Out: 3.3 V within 3 %, 2 A continuous. Typical loads are an ESP32 with its radio bursts of about half an amp, or an LTE modem card.
- An enable pin I can leave unconnected, in which case it runs.
- Idle draw under 50 µA, because some of these projects do run from batteries.

It must need nothing else on the host. No capacitor "within 5 mm", no resistor to set the voltage.

**Height**

2.5 mm from the host's surface to the top of the tallest part, everything counted: solder, tile board, tolerances. I'd have liked 2 mm, but the board house won't make half-holes in anything thinner than 0.6 mm. All parts go on top, since the underside has to lie flat.

**Heat**

This is the bit I can't judge. At 2 A I'd expect about 1 W lost from a 12 V input, a little more from 15 V, on something smaller than a thumbnail. Nearly all of it has to go out through the pads into a host board I haven't designed yet. Say a 50 x 70 mm two-layer board with a fair amount of copper around the tile, in still air at 40 °C. There it should carry 2 A for ever with the converter below 110 °C. On stingier hosts it will do less, so please tell me what I can draw from one with hardly any copper; 1 A would be respectable.

I solder with an iron as often as with paste. Pads hidden underneath are fine as a bonus for people with a hot plate, but the tile has to be safe, and meet the 2 A figure, using only the edge pads. Those should sit on a 2.54 mm pitch so it also drops onto perfboard. Which way round it goes must be obvious.

**How I'll abuse it**

I plug 12 V supplies in live, through a metre or more of thin cable and a barrel jack. Two of my earlier boards died at exactly that moment; I've since read that the input can ring to nearly twice the supply. The tile has to survive that by itself, and also a shorted output. Reversed input I can live without if it costs height or efficiency; tell me which you chose.

The loads often include a small radio, so the tile shouldn't spray switching noise into the wires that leave it.

**Making it**

JLCPCB will assemble these, perhaps 50 at a time. Two layers would be nice, but take four if that's what gets the heat out. The converter, the pad order and how the panel is broken apart are your call. Please send a footprint for the host with the copper you'd like to see under and around it.
