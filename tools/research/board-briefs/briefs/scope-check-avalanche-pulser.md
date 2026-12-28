# Plug-on avalanche pulser to check a used scope's bandwidth

An old oscilloscope may say 350 MHz on the front, but that doesn't mean it still is, or ever was. I mend them, and I'd like to find out without borrowing a fast generator. The idea: a thing about the size of my thumb that pushes straight onto the channel's BNC, no cable, runs on one AAA cell, and fires a fast clean step into the 50 ohm input. I read the rise time off the screen and do the sum.

The classic circuit is a little switching transistor overvolted until it avalanches. It works, but most of the ones I've seen discharge a capacitor of a few picofarads, which gives a spike about a nanosecond long. That's no good to me. A 350 MHz scope needs a full nanosecond just to climb, so it never reaches the top of the spike and I've no idea where 90 % is. I want a *flat* pulse: stay up for about 3 ns, then I don't care how ugly the fall is.

So, at the BNC into 50 ohms:

- rise time 350 ps or better, 10 to 90 %
- top settled to within 10 % after the first nanosecond, and flat for the rest of the 3 ns
- somewhere between 1 and 2.5 V peak, never more than 5 V, even into a 1 Mohm input
- repeating by itself, 10 to 50 kHz, fast enough for a bright trace on an old analogue scope

A 350 ps source reads about 780 ps on a true 500 MHz scope, which I can correct for. Above that it isn't an honest test, and I'm not asking for one.

The bare transistor will probably throw 20 V or more at a matched load, for half an amp or so. That's far too much for a scope's 50 ohm termination to see on a regular basis. Scope inputs aren't perfect either, and with no cable between us whatever bounces off the input comes straight back to the transistor and then shows up on my nice flat top, unless the pulser itself looks like a decent 50 ohms.

The transistor should be an MMBT2369A, which I can actually buy. Avalanche isn't on its data sheet. In one well-known batch test roughly one in five of the old metal-can version simply didn't do it, and the ones that do fire at different voltages. So I need the high-voltage supply adjustable over about 50 to 110 V with a small trimmer, and I need to be able to change the transistor with an ordinary iron without wrecking what's around it. A test point to read the high voltage with a 10 Mohm meter would help, provided the meter doesn't pull it down. There's hardly any charge in this thing, but it should be hard to touch the 110 V while pushing the board on.

Now the awkward bit. The fast path is the transistor, whatever stores the pulse, and the output, and any inductance in there is the difference between a clean edge and a ringing one; a few millimetres of wire is several nanohenries. Right beside it, on the same scrap of board, there's a converter turning one tired cell into 100 V. If its switching gets onto the high-voltage line, the firing moment wanders and the trace smears. If it gets onto the output, I'll see it on the baseline at a sensitive setting. I want the baseline quiet to a few millivolts before the edge.

Power: one AAA, alkaline or NiMH, so 1.6 V fresh down to 1.0 V, and it must start at 1.1. Forty hours on a cell is plenty. The pulse itself uses only a few milliwatts. Slide switch, a light if you can afford the current, and no harm done if the cell goes in backwards.

Mechanically it hangs off the scope by its connector. A male BNC that mounts on a board would be ideal, but 50 ohm ones are scarce. An edge-mount SMA with a one-piece SMA-to-BNC-male adapter is acceptable. Keep it narrower than 25 mm so it doesn't foul the next channel, and the board no longer than about 75 mm, cell holder included but not the adapter, so it doesn't lever on the socket. If you store the pulse in a length of line on the board, you'll need over 200 mm of it in that space, and folds that talk to each other will put steps on the top. Four layers is fine. How you store the energy is your business, as long as the top is flat. I can fit the connector and battery holder myself.

It doesn't need a trigger output, a microcontroller or a charger. The scope can trigger on the edge.
