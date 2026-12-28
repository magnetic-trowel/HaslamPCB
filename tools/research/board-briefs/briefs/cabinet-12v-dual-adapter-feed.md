# Two adapters, one 12 V feed, and a light when one dies

The network cabinet on our loading dock hangs off a single 12 V wall adapter. When that adapter quits, usually on a weekend, the door readers and the switch go with it. I want a small board that takes two ordinary 12 V, 5 A adapters, plugged into different outlets, and gives one 12 V feed. Either one can die, or be pulled by a cleaner, and the cabinet carries on. Then somebody has to know: a spare that failed in March is no spare.

**In and out.** Two barrel jacks, 5.5 x 2.5 mm, centre positive, that can honestly carry 5 A all day. One screw terminal for the load, 5 A at most in total. The adapters are cheap ones and may differ by half a volt, so I don't expect them to share the load. One doing all the work is fine.

**Losing one.** It may fade out, go open, or fail as a dead short. In all three cases the feed must stay above 10.5 V, since the switch reboots below that. Plugging the replacement in live must not upset it either.

**Telling us.** A green light per input, on only while that adapter is actually delivering a healthy voltage, say above 11 V. I tried this with two diodes, and the light on the unplugged side kept glowing faintly from current leaking back through its diode. That is exactly the lie I don't want. The lights are read through the cabinet's glass door, from across the room.

There is also one relay contact for the building alarm panel, 24 V and under 100 mA. It should report trouble if either adapter is lost, and also if both are, when the board has no power at all. A blip shorter than a second shouldn't call anyone out.

**Heat.** The cabinet is closed and reaches 50 °C. Those diodes ran at over 2 W and browned the board. I'd like it under 1 W at full load, jack contacts aside, with no fan or heatsink.

A centre-negative adapter will get plugged in one day. It should do nothing, and harm nothing.

No processor, please. Four screw holes, and jacks and lights along one edge.
