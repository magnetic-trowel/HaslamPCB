# Offline supply to replace the mains transformer in a 25 W tube guitar amp

The mains transformer is the heaviest thing in each of the sixty or so tube combos we rent out, and the part that costs my repair bench most. An amp with a 120 V primary is no use in Hamburg. I want one board that takes any mains, makes every voltage the amp needs, and doesn't come back to me.

The amp is a normal class AB combo: two EL34s, five 12AX7s, grounded steel chassis, spring reverb. What the board has to deliver:

| Rail | Load |
|---|---|
| B+ 300 V DC | 60 to 80 mA at idle, 150 mA average flat out |
| Heaters 6.3 V DC | 4.5 A steady, design for 5 A |
| Grid bias, negative | adjustable from -20 to -55 V, a few mA |

Input is 90 to 264 V AC, 45 to 65 Hz, from house power, long extension reels and rented generators. That is about 77 W out at full tilt. I'd like 85 % efficiency or better, because the chassis is already at 55 °C with the tubes on and there is no fan.

It has to be silent, and that worries me more than anything else. The first grid sees a couple of millivolts from a pickup and there is enormous gain behind it. We tried two generic switchers bolted together. One dropped into burst mode at idle and whistled through the speaker, and the pair of them produced a warble that came and went with the line voltage. The worst of it didn't come in as ripple on the outputs at all. It was high-frequency current getting across the transformers from the mains side and going home through the guitar cable shield. With the volume up and no guitar plugged in, I want to hear tube hiss and nothing else. Nothing on this board should operate, idle or beat in the audio range at any load the amp presents.

The B+ load isn't a steady one. On a low E the output stage pulls current in lumps about 165 times a second, peaking near 240 mA, and a hard chord goes from idle to that at once. B+ should stay within 10 V through it, and the heaters must not notice: 6.3 V within 5 % at the tube sockets whatever B+ is doing, including B+ switched off and the heaters alone. The heater wires are about 40 cm long. Cold heaters look close to a short circuit and draw several times their running current for the first seconds. The board has to push through that calmly.

Order matters for tube life, and for my repair budget:

- Heaters and bias come up first. B+ waits about 30 seconds until the cathodes are hot.
- If bias is lost or out of range, for any reason, B+ stops within 20 ms, in hardware. Two red-hot EL34s cost more than this board.
- The front-panel standby switch, a plain contact on half a metre of wire, turns off B+ only. That wire must not carry high voltage.
- At switch-off, bias has to outlast B+.
- After a half-second dip in the mains I'd like the music back quickly. After a real power cut I want the full warm-up. Work out how to tell them apart.

My techs will have their hands in here. B+ must fall below 50 V within 5 seconds of losing power, with nothing connected to it, and there should be a lamp driven by the high voltage itself so it can't lie. The mains-side reservoir needs the same thought. Short circuits on B+ happen (tubes flash over) and must not destroy anything. After a short it may try again or wait for the power switch, whichever you can defend. Please add indicators that tell a tech which rail is missing.

This replaces a safety transformer, so mains to output needs reinforced insulation, and the chassis is protective earth. Keep leakage to earth under 0.5 mA because a rack of these may share one residual-current breaker. The B+ and heater returns should reach the amp as separate wires; I will decide where they meet chassis.

It must fit the old transformer's place: 150 x 100 mm, no more than 45 mm tall, mounted flat against the chassis on standoffs. Mains goes in at one short end, outputs leave at the other, all on screw or locking connectors that survive a van. The reverb tank sits 20 cm away and picks up stray fields.

One converter or several, topology, regulation scheme and controllers are up to you. Custom-wound magnetics are fine if a winder could make them from your drawing in batches of twenty. Fuses should be ones I can replace without a soldering iron, and I'd take a slightly bigger capacitor with a real 105 °C life over a clever small one. No processor unless you can show me it earns its place.
