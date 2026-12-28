# Mistake-proof prototyping shield for a classroom

Thirteen-year-olds learn electronics by plugging wires into the wrong hole, and I don't want to train that out of them. I want it to stop costing me Arduinos. We have fifteen Uno R3 boards, each powered from a school laptop's USB port, and I lose about one a month to a shorted 5 V pin or a stray wire from the 9 V battery we use for motors.

What I have in mind is a shield that stays on the Uno all year. A mini breadboard (170 holes, 47 x 35 mm, stuck down with its own tape) sits on top. Along its edges are sockets for jumper wires: digital pins 2 to 9, analog pins A0 to A3, ground, and one 5 V supply. Pupils never touch the Uno's own headers.

**The 5 V supply.** It should give 200 mA and lose no more than half a volt on the way. When somebody shorts it:

- a red light comes on beside it
- the Uno keeps running its sketch and the laptop doesn't complain, so the whole lot has to stay under 500 mA, even in the first instant
- pull the wire out and it comes back without anyone pressing anything

**The battery.** Any hole, signal or 5 V, has to survive the battery's plus wire for a whole 50-minute lesson. A fresh one measures 9.6 V, and its minus is on our ground. That includes the case where the USB cable has been pulled out and the Uno is dead. Uno, shield and laptop should all be fine afterwards, with nothing to replace.

I know a resistor in each signal line is the usual cure, but the current it lets through has to go somewhere, and I don't want it pushing up the Uno's 5 V line. Too much resistance and the LEDs go dim: a red LED with the 330 ohm resistor from our kit should still get about 4 mA. Nothing pupils can touch should get hot enough to hurt.

**Fitting it.** Standard Uno shield outline and headers, nothing stacked on top. The Uno's USB socket is a tall metal box right under one end of the shield, so nothing on the underside may touch it. I need to reach a reset button and see a pin 13 light with the shield on. Make the labels as large as will fit.

Two layers and ordinary parts, please, because the school is paying for fifteen. A battery connected backwards is out of scope; ours have a keyed plug.
