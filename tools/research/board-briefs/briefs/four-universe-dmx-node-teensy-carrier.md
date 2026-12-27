# Four-universe lighting node, carrier for Teensy 4.1

This is a small stage box for hire stock. One network cable brings Art-Net or sACN lighting data in, and four DMX outputs go off to four parts of the rig. It lives on a truss or behind an amp rack, gets plugged up by whoever is nearest, and has to work on the night. I have the firmware running on a Teensy 4.1 with a breadboard of transceivers; now it needs a real board.

**Teensy.** It plugs into sockets, so a dead one can be swapped in the interval for one straight out of the packet. That means no cutting of pads on its underside. It has the 10/100 Ethernet PHY on board, but no transformer or jack: those are on your side, reached through its small six-pin header. The SD slot and USB connector must stay reachable with the lid off. Its pins are 3.3 V only.

**Power.** A 9 to 15 V DC adapter on a locking barrel jack, and we've all seen a reversed one. I expect the box to draw about 3 W. Someone will plug in USB for a firmware update while the adapter is on. The Teensy joins its USB 5 V directly to its supply pin, so please make sure we don't push current back into their laptop.

**Outputs.** Four 5-pin female XLRs, transmit only, each a full 512-channel universe at 250 kbit/s. Each feeds up to 300 m of 120 ohm cable with a terminator at the far end and up to 32 fixtures on the way. All four run at the same time at the full refresh rate, about 44 frames a second.

What I care about most is that the outputs are independent. If a forklift crushes one cable and shorts any of its wires together, for the rest of the show, the other three universes and the network must not notice. The four runs may also end in equipment on different mains phases, with tens of volts between their grounds, so each output needs its own isolation, from the electronics and from the other three. Doing that four times over without spending more than the Teensy costs is the interesting part. The barrier is for ground differences and noise, not for mains safety.

**The classic accident.** Somebody uses a 3-pin adapter and patches an output into a microphone input with 48 V phantom power switched on. That puts 48 V on both data wires relative to the shield, through 6.8 kilohms each, and it may stay there all evening, with our box on or off. The port should survive and work again once it is patched correctly. Ordinary static from cables dragged over carpet should not upset anything either.

**Front panel.** XLRs along one long side; network, power and a small recessed button for my firmware to read (hold it to restore the network settings) on the opposite side. I want a light per universe that shows data really leaving, plus power and network link. The case is a plain aluminium extrusion we'll pick to suit, so keep the board to about 160 x 100 mm.

Transceivers, isolation method, supply arrangement and how the cable shields relate to the metal case are yours to decide, but tell me what you did about the shields. No RDM, no DMX input, no PoE.
