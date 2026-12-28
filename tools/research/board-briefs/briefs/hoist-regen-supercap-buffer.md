# Energy catcher for a 48 volt lab hoist

A small hoist and a robot arm in our university workshop share one 48 V supply. When the hoist comes down, its drive pushes power back up the wire, the voltage climbs, and at 56 V the supply trips. Right now a brake resistor burns the energy off. I want to keep it and use it on the next lift.

The storage is bought: a supercapacitor bank, 10 farads, 30 V and no more, with cell balancers and a 10 k thermistor. Worked between 15 and 30 V it holds about 3.4 kJ.

**The job**

The heaviest load is 150 kg over 2.5 m, about 7 seconds each way, one trip up and down every minute all day. Coming down it gives back up to 400 W. Going up it takes close to 700 W.

- Down: the bus stays under 54 V and the supply notices nothing.
- Up: the supply gives at most 8 A and the bank makes up the rest while it has charge. The bus stays above 46 V.
- Bank full or hot, or converter dead: switch in the old resistor (6.8 ohm, 100 W, copes with one full descent at a time). That has to work even if a processor has frozen.

The drives won't tell you anything. You can only go by the terminals. The supply runs through your board, so you can see its current too. But the drives chop at 20 kHz and I see 1 to 2 V of hash on the bus. They hold only about 2,000 µF, so when the hoist goes from lifting to dropping you have under a millisecond before the voltage is too high.

**What bolts on**

| Terminal | What it sees |
|---|---|
| Supply in | 48 V, 15 A |
| Bus out | both drives, 15 A, 1 m cable |
| Bank | 0 to 30 V, up to 27 A, 0.5 m cable; thermistor |
| Resistor | about 8 A when on |
| Emergency stop | dry contact, 10 m cable |
| Fault out | volt-free contact, 24 V |

**Things that worry me**

On Monday morning the bank is properly flat, and a flat bank looks like a dead short. It should fill to working level by itself in under two minutes, pulling no more than 2 A from the supply. The hoist should run on the resistor meanwhile, and a lift then needs nearly all 15 A, so filling must give way to it.

The other worry is the opposite. If the 48 V goes off with the bank full, or a crushed cable shorts the bus, I don't want the bank feeding it by some back way through the converter. When the emergency stop opens, the bank must be cut off from the bus within 20 ms and stay off until reset. The resistor should still work then, because the load may be moving.

Please add LEDs for bank level and for "resistor in use".

It mounts on a steel panel, which can carry heat away, in a cabinet that gets to 45 °C with no fan. Board up to 160 x 120 mm, nothing over 40 mm tall. How many converter stages, how fast they switch and how it's controlled are up to you. Aim for 93 % each way at 300 W with the bank half charged.
