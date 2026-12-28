# DDR4 SO-DIMM riser with logic analyser taps

Memory training is the week of our firmware bring-up lab where students have to take my word for it. I want them to watch it happen on a live machine: a passive riser that plugs into the SO-DIMM slot of our laptop-style boards, carries the original module, and lets a logic analyser listen to the bus.

One end is a DDR4 SO-DIMM edge that goes into the slot as a module would. On top of the other end is an ordinary 260-position socket, so the module lies further out and the same way up. Every contact passes straight through. Unbuffered non-ECC modules only.

I want to see the whole command, address and control group with a clock, reset and alert, plus one complete byte lane with its strobe and mask: about 45 lines. Which lane is up to you. The analyser inputs are 50 ohm to a termination voltage we can set, and need at least 50 mV of swing. Bring the taps to a dense connector I can buy, with a pin list; I'll have the cable made.

We write the firmware, so we choose the memory speed. The riser has to train at 1600 MT/s, the slowest standard DDR4 speed, and pass a memory test overnight, analyser connected or not. The machines normally run 2400; design for that, and I'll accept what we measure. Firmware can train away a delay common to a group, but not an echo or skew inside the group, and this bus already ends in one connector before we add another and 45 taps.

The module can pull 3 A at 1.2 V through the riser. Please don't lose more than about 20 mV there and back.

The slot opens outwards at the edge of our boards, with free bench beyond and nothing above. The riser goes in at an angle and is pressed down like a module, the slot's latches must catch it, and over the motherboard there is only the room a double-sided module gets, about 1.2 mm underneath. Past the board edge its shape is free. The edge has to be the standard 1.2 mm thick. Risers stay fitted all term; the probe cable comes and goes weekly and must not lever the riser out of its slot.

Six layers is fine.
