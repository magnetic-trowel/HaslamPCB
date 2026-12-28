# Tap-to-run control for a camper hatch actuator

The roof hatches in the campers I fit out are moved by an electric actuator, and each needs one small board that runs it from a single rocker switch. The actuators have two motor wires and nothing else. Any limit switch I add ends up in the wet with a broken wire, so the board has to know from the motor current that it has reached the end.

**How it should work**

The rocker is a spring-return type, up and down, centre off. Tap up and the hatch runs all the way open. Tap down and it runs shut. A tap on either side while it's moving stops it. If it stalls, at either end or on something in the way, the board cuts the motor within half a second and waits. The next tap must be able to drive it back the other way.

If the battery is disconnected mid-travel, it stays put when power returns. A full stroke takes about 20 seconds, so if it's still running after 40, stop anyway.

**The motor**

12 V brushed, 4 A running and 10 A stalled on a 12 V supply. In winter with stiff grease I've seen 5.5 A for the first few seconds. The start-up kick is as big as a stall but gone in about 200 ms. The awkward case is a hot motor on a tired battery, where a true stall may be only 7 A. On a cold morning with the engine charging it can be nearer 14 A. My last attempt used a resettable fuse. It tripped in August and did nothing in January.

Closing takes less current because the hatch helps it down, so give me a separate trip adjustment for each direction, by screwdriver. A stalled actuator still pushes hard. I'm not calling this anti-pinch: the switch is mounted in sight of the hatch and has a warning label. But I'd like to set the closing side as low as it will go.

Going straight from one direction to the other draws far more than a stall and ruins contacts, so make it pause until the motor has stopped. Whatever happens, both sides of the drive must never be on together, including while the battery voltage is dipping.

**Supply and wiring**

It runs from the leisure battery, 11 to 14.5 V, with the usual alternator spikes when the engine is running. There's a 15 A fuse at the battery and about 4 m of cable. One day I'll connect it backwards, and I'd like to lose a fuse and not the board. It's connected all year, so idle draw should be under 1 mA.

**Fitting**

It goes behind trim in a dry but unventilated spot, -15 to 60 °C. Screw terminals for battery and motor that take 2.5 mm² wire, and something smaller for the rocker, which is on 3 m of thin cable running beside the motor wires. A little light that shows it stopped on a stall would save me phone calls.

No microcontroller please. I want something I can still repair in ten years with parts from any supplier. Relays or transistors, I don't mind.
