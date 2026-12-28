# 600 W PC power supply fed straight from the house battery

You know our place is off grid: solar, a 16-cell lithium iron phosphate pack and an inverter. The machine I render and play games on is the biggest regular load, and it annoys me that 52 V DC becomes 230 V AC only for the PC supply to turn it back into DC. I want a board that goes inside a gutted standard ATX supply shell (150 x 86 x 140 mm, one 120 mm fan over the board) and runs the PC directly from the battery.

**Input.** The pack sits at 51 to 54 V most of the time, down to 44 V when nearly flat and 58.4 V at the end of charge. When the battery's own protection opens while the sun is out, the charge controller lets the bus jump before it catches itself; I have recorded 66 V for some milliseconds. Shutting down is fine, dying is not. The feed is 5 m of 16 mm² pair through a DC breaker, and I will certainly close that breaker onto a discharged board, and one day connect the wires backwards.

**Outputs**, 600 W total:

| Rail | Continuous | Notes |
|---|---|---|
| 12 V | 50 A | nearly everything runs from this |
| 5 V | 15 A | drives, USB; 90 W limit shared with 3.3 V |
| 3.3 V | 10 A | |
| 5 V standby | 3 A | alive whenever the battery is connected |

No -12 V; my motherboard doesn't use it. Connectors are the normal ones so I can use ordinary cables: 24-pin motherboard, 8-pin CPU, a 12V-2x6 for a 300 W graphics card (it should tell the card 300 W, no more), and one feed for drives. The usual handshake applies: the motherboard pulls the power-on line low, and power-good comes up 100 to 500 ms after the rails are right and drops before they fall. Normal PC limits are fine, 5 % on each rail and 120 mV peak-to-peak ripple on the 12 V.

The part I'd like your brain for is the graphics card. Current PC supply rules say a unit this size has to ride through short overloads of its whole rating: 200 % for 100 µs, 180 % for 1 ms, 160 % for 10 ms and 120 % for 100 ms, with the average staying within 600 W. My first thought was a big bank of output capacitors. That may do for the 100 µs one, but 180 % for a millisecond is 40 A over the rating and I don't think any bank that fits will carry it. The cooling only has to cover the 600 W average, but a gulp must not trip the supply and a real short still must, at once. The graphics connector may dip to 11.1 V during these; the motherboard should not see less than 11.4 V. On the input side the same gulp approaches 30 A through that long cable, and I don't want the cable and the input capacitors ringing against each other.

I'm after 95 % efficiency around 300 W and no worse than 94 % at 600 W, board input to output connectors. That still leaves nearly 40 W in the box at full load, in a room that reaches 35 °C. Below 200 W the fan should be off or inaudible.

At night the PC is shut down but the supply stays connected, so the standby side has to be frugal: under 0.2 W from the battery with nothing drawing on 5 V standby. That's 4 mA at 52 V, for everything on the board that is still awake.

What frightens me is one shorted transistor putting 58 V onto a 12 V rail with two thousand euros of computer on it. I want something independent of the main controller that catches this fast enough to save the PC, even if it takes a fuse with it. Shorts on any output should shut down cleanly and stay off until power-on is cycled.

I'm assuming no isolation is needed, because battery negative is bonded to earth at the inverter and the PC case ends up on the same earth. That does mean that if the negative feed comes loose, the return current will look for another way home through the monitor cable or the mains earth. If you think that needs detecting, or that I'm wrong about isolation, say so.

Number of phases, switching frequency, whether 5 V and 3.3 V come from the battery or from the 12 V, and how the heat gets out are up to you. Thicker copper and six layers are fine if the current needs it. I'll do the metalwork, cables and fan. No monitoring software, though a status LED visible through the grille that shows why it tripped would be lovely.
