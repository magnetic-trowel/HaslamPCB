# Dust extractor switch for a saw on a different breaker

Home woodworkers keep asking us for a box that starts the dust extractor when the saw starts. Most of what is sold puts both machines on one outlet. A 12 A saw plus a 10 A extractor is 22 A, and a typical North American garage circuit is 15 A. Ours has two cords, one per circuit, and two outlets.

**Behaviour.** Saw starts, extractor starts within half a second. Saw stops, extractor runs on for about 8 seconds to clear the hose. A three-position switch gives off, automatic and always on. After a power cut in automatic, the extractor stays off until the saw really runs.

**Running or asleep?** Tools with soft-start electronics draw 30 mA or so while idle. The smallest sander we care about draws 2 A, often chopped by a speed control. The saw pulls 12 A in use and perhaps 80 A for a moment at start or when the blade jams. The sensing has to separate the first two and shrug off the last.

**Switching.** The extractor is a 120 V motor, 10 A running, with a similar start surge, several times an hour for years. A switching element that welds shut after one season is a return. The electronics should idle under 1 W.

**The danger.** Customers will think of this as two 120 V circuits. If the breakers sit on opposite legs of the panel, there is 240 V between the two hot wires. The neutrals must not meet either, or one circuit's return current ends up in the other's wire. We want reinforced insulation between everything on the saw circuit and everything on the extractor circuit, judged for a box that will fill with fine, slightly damp sawdust. Protective earth is the only thing they share.

The board goes in an unvented plastic wall box, in a garage between -10 and 40 °C, and takes 14 AWG stranded wire. Copper carrying 12 A for an hour should not rise more than 30 °C.

We'd rather have no microcontroller, and definitely no radio. How to sense, switch, time and power it is open, as is whether the saw's conductor crosses the board at all. Our test lab handles certification, but don't hand them something that will obviously fail.
