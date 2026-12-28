# Buried decoder for a latching irrigation valve on a shared pair

A hundred valves in the university's teaching orchard currently need a hundred wires back to the shed. Our final-year team wants to replace them with one buried pair looping past every valve box, with a small potted decoder at each valve that takes both its power and its orders from that pair. Another subgroup is building the shed end. We need about 120 decoders by spring planting, at roughly $12 each in parts.

**The line.** The shed sends about 36 V as a square wave that keeps reversing, because steady DC eats buried copper wherever the insulation is nicked. Commands are carried in the timing of the reversals, at around 1 kbit/s. Installers will connect the two wires either way round. The pair is up to 2 km long and partly reused thin cable, so a decoder may see anything from 20 V to 42 V, sagging while others recharge. It should load both polarities equally.

To answer, a decoder draws an extra 20 mA in timed slots of 10 ms, and the shed looks for that step in the total current. Everyone else has to hold their own consumption steady while one is talking.

**Current.** With a hundred on one pair:

- 0.5 mA average or less at rest, everything included
- never more than 5 mA while recharging, even when all hundred start from empty together after a power cut

**The valve.** Two wires, under 2 m, to a DC latching solenoid of about 7.5 ohm. It wants at least 9 V and no more than 12 V across it for 50 ms, one polarity to open and the other to close. That is 1.2 A or more, so the energy has to be gathered slowly beforehand. It must be ready for the next pulse within 30 seconds, even at 20 V.

If the pair is cut or the shed loses power for more than a few seconds with the valve open, the decoder must close it from its store (once recharged after opening). Refuse to open when there isn't enough stored to do the job. Apart from that one closing pulse, power arriving, fading or bouncing must never fire the valve. The reply should say whether the pulse current looked normal, so we can find broken and shorted coils.

**Lightning.** Aim to survive 1 kA, 8/20 µs, between the two line wires, repeatedly. Both wires can also jump several kilovolts relative to the wet soil around the valve. There will be no earth rod; leave the solenoid floating. A protection part that has started leaking matters nearly as much as a failed one: it takes current from everybody.

**Shape.** It slides into a plastic tube of 30 mm inside diameter and gets filled with resin, wires out of one end. The board can be at most 26 mm wide and 100 mm long, and the storage has to fit in the same tube. Expect -5 to 60 °C. Nothing can be repaired after potting, so we need to program it, give it an address and test it fully from one side beforehand.

We haven't settled how to store the energy (a big capacitor at line voltage, or a smaller one charged higher), which small microcontroller to use, or how the pulse voltage is held as the store empties. Those are yours. Two layers, assembled on one side if possible.
