# Eight-module inference card for a second-hand office PC

A few dozen wildlife cameras produce more pictures than our volunteers can sort. We have a pile of retired small-form-factor desktops and no money for cloud processing. One desktop should do all the animal detection, with a single card doing the heavy work.

We already own a reel of Google Coral Accelerator Modules, the solder-down 15 x 10 mm type, and will supply them for assembly. Put eight on one card. The PC must see eight separate accelerators, each on its own PCIe Gen2 x1 link, without needing any BIOS option to split the slot; these machines don't have one. The PC side should be Gen2 x4 and still work if the slot gives us less.

The card has to be low profile, half length and one slot wide, with everything powered from the slot. There are no spare supply cables in these PCs, and the slot is only good for 25 W in total.

Power is where I expect trouble. A module idles around 0.4 W and averages under 0.5 A at 3.3 V, but during a detection it jumps to roughly 3 A, faster than 1 A per microsecond, for some tens of microseconds. Nothing stops all eight jumping together, so allow for 24 A. Each module needs 3.1 to 3.63 V, and the top figure is also its damage limit, so there's no room for overshoot when they all let go again. The motherboard shouldn't feel those jumps either; an old PC that resets at 3 am is no use to us.

Heat comes second. Air inside the case is about 45 °C and hardly moves. The modules should stay below 70 °C on their surface. I can fit one shared heatsink with a small fan if the card gives me mounting holes and a controlled fan connector, and the whole lot stays in one slot. Each module can signal that it is too hot. Slowing down is fine, but a module that asks for shutdown must be switched off without taking the other seven with it.

I'd like a light per module showing it is up. The switch chip, supply arrangement and module positions are your choice. Six layers is acceptable. Drivers and software are ours.
