# One-shot overvoltage guard for rebuilt e-bike packs

Two e-bike battery managers have now crossed my bench with the charge transistor failed stuck on, and nothing else stood between the charger and a fire. The packs are ones I rebuild for friends and for our repair café, mostly 10S, 13S and 14S, ordinary 4.2 V lithium-ion cells. Their main BMS is usually whatever came with the pack or a cheap replacement.

What I want is a small second guard that shares nothing with the BMS. It looks at every cell on its own. If any one of them stays above roughly 4.25 to 4.30 V for a second or more, or the pack gets hotter than about 75 °C, it cuts the main positive lead, permanently. For the cut I'm set on one of those three-terminal surface-mount fuses with a heater inside: the heater melts the link when you put pack voltage on it. A MOSFET switch can fail shorted, which is the very fault I'm trying to cover. No processor and no firmware, please. I want to understand all of it by looking at it.

**Where it sits.** Between the cell stack's positive end and everything else, so both charge and discharge current go through it. Heavy wires, 10 or 12 AWG, soldered straight to the board. The sense leads arrive on a 2.5 mm pitch balance connector like the BMS uses (JST XH style, up to 15 ways), tapped off the same cell joints. A thermistor on a 150 mm lead gets taped between the cells.

**Current.** 30 A continuous, 45 A for ten seconds up a hill. The link is around one or two milliohms, so it makes a watt or two all day, and it's a part that works by melting. How the board carries heat away from it, or fails to, decides whether it holds on in July. Pack air can reach 55 °C.

**The heater.** This is where I got stuck. These fuses come in versions for a band of pack voltage, and the heater takes something like 0.6 to 2 A depending on version and voltage. One layout with a different fuse fitted for 10S, 13S or 14S is fine; tell me which goes with which. A full 14S pack is 58.8 V. I need it to open for certain from full down to about 3.4 V per cell, since overheating can happen at any charge. Below that, just tell me where it stops working. Once the link has gone, nothing on the board should go on cooking, whether the charger is still plugged in or not.

**It must not go off by accident.** A blown one means I open a glued pack, and after the second time people will bypass it. The things I worry about:

- Plugging in the balance lead, or soldering cells in whatever order my hands get to them. Halfway through, some cells look wildly wrong for minutes.
- Controller noise. It chops 30 A right beside the sense wires.
- Imbalance or a flat cell. Not its business. It should ignore undervoltage entirely.
- A balance wire breaking off inside the pack. That shouldn't blow the fuse, but it does leave a cell unwatched, so if there's a cheap way to see it at service time I'd like it.

If you have to choose, I'd sooner have one dead part cause a needless trip than have one dead part quietly leave the guard useless.

**Testing it.** I need to prove the entire chain on the bench, from a fake high cell through to the heater drive really delivering its current, without spending a fuse. I also need to do it again two years later. Whatever puts it in test or disarms it during assembly has to be impossible to miss, because the worst outcome is a pack that leaves here with the guard switched off.

**Living in the pack.** It's connected for life, and packs sit in sheds all winter, so keep the drain under 10 µA in total and spread evenly over the cells. It goes under the shrink wrap next to the cells: 80 × 35 mm at most, 8 mm tall including connector. Remember that neighbouring sense contacts are only one cell apart but the ends are nearly 60 V apart, there are bare cells behind it with hundreds of amps to give, and shed air is damp.

It doesn't need to break a dead short. That's the pack fuse's job, and I know these small parts can only interrupt around a hundred amps. No balancing, no Bluetooth, no charge gauge.

I'd build twenty at first, machine assembled, two layers if the current allows it. You pick the detector, the heater switch, the arming method and the copper weight, but explain the arming to me as if I'll be doing it tired.
