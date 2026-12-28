# Eurorack skiff supply fed by a 12 V brick

Buyers of my shallow wooden synthesizer cases, 60 to 84 HP wide, keep asking for one with the power already in it. I'm a joiner and I don't want mains inside a wooden box, so the case will come with an approved 12 V, 5 A desktop brick and your board goes between the brick and the modules.

**What it has to deliver**

| Rail | Current |
|---|---|
| +12 V | 1 A |
| -12 V | 1 A |
| +5 V | 0.5 A |

All three at once, for as long as someone cares to play. The small ready-made boards I've looked at give up at around 0.7 A on the plus side and 0.4 A on the minus, which half a dozen digital modules will eat.

My first try sent the brick's 12 V straight through to the modules and only made the other two rails. It worked on the bench. In a case, the +12 V moved every time somebody plugged a module in, and oscillators drifted with it. Bricks vary too: after the lead and the plug I've measured anything from 11.2 to 12.8 V at the board. The +12 V needs to be held within 2 % over that whole range, same as the -12 V. The 5 V can be looser.

**Connections**

- Barrel socket, 5.5 x 2.1 mm, centre positive, at the back edge. Most cheap ones aren't good for the full input current. Somebody will plug in a reversed supply one day, or a 19 V laptop one. Neither should do harm.
- A power switch, on two wires to the case side.
- Two standard 16-pin Eurorack power headers, with shrouds so the plug only goes in one way. Mark the -12 V end large enough to read in poor light, because a ribbon the wrong way round kills modules.
- Screw terminals carrying the same rails, for people who add a bus board.
- A light for each rail.

**Manners**

The three rails should come up together and go down together, with no thump. Expect up to about 500 µF on each 12 V rail once the case is full.

People plug modules in live, whatever I tell them, and sooner or later one is shorted. A short on one rail may take the other two down with it, but with nothing on the board or in the ribbon cooking, and it should come back by itself or at the switch once the fault is gone.

**Noise and heat**

This feeds audio gear. I'd like switching ripple under 10 mV peak to peak on both 12 V rails, and nothing audible even when the case is almost empty and the supply is loafing. A friend's supply has a faint whistle that slides up and down with load, and I don't want that.

At full load there'll be roughly 5 W of waste heat, in a closed wooden case with no fan, where the air may already be at 40 °C. The board can't rely on a metal panel to lose it.

**Size**

It screws to the case floor underneath the modules, so 25 mm total height including the headers, and no more than 100 x 60 mm. M3 holes in the corners, please. How you make each rail is your business.
