# Hot-wire foam cutter base for a Pico

I cut wing cores from polystyrene, and a wire on a plain power supply is maddening: right in still air, too cold once it's buried in foam, then so hot at the exit that it melts a crater. I'd like a base for my Raspberry Pi Pico that holds the wire at a set temperature, from 150 to 400 °C.

Use the wire itself as the sensor. Nichrome's resistance barely moves: the common 80/20 kind gains about 3 % between cold and 300 °C. I'd like to stay within 15 °C, so do the sums before choosing how to measure. The wire hangs on 1.5 m of flex and two spring clamps, which drift by more than that on their own. And that wire is being switched at up to 5 A meanwhile.

Power is a 12 V or 24 V brick on a barrel jack or screw terminals. Wires run from 2.5 to 8 ohms. Sooner or later I'll clip a short one on the 24 V brick, and nothing should cook.

A foot switch must be held down for any heat. If the wire snaps, the output goes off and stays off until I press the pedal again. If my code crashes with the heat on, the wire must go cold by itself.

Run the Pico from the same brick, with its USB socket reachable while I tune.
