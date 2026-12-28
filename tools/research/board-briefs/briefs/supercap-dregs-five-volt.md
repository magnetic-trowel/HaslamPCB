# Five volts from one supercapacitor, down to the dregs

You know the wind-up lantern I've been building with the kids? The crank side works now. It fills a single 100 F, 2.7 V supercapacitor, and the crank box stops by itself at 2.7 V. What I'm missing is the board after it: something that turns the capacitor into a steady 5 V for the lantern and, later, a little music box. Both want 250 mA at most, and I'd accept 5 V within 5 %.

The ready-made boost boards I tried give up somewhere around 1.5 V, or won't start again without help. A capacitor isn't like a battery, though: its voltage slides all the way down as you use it. If the board keeps going until 0.9 V we get about 324 of the 365 joules, and I'd like to see three minutes at full load from a full charge.

Near the end it gets ugly. The same 1.25 W that took half an amp at the start takes about 1.7 A at 0.9 V, so every hundredth of an ohm between the capacitor and the output starts to matter, including the switch and the connector if you use any.

Then there's the stop. When the load goes away the capacitor springs back by up to a tenth of a volt, and my last attempt used that to restart, die and restart, so the lantern stuttered for a minute. I want one clean stop: output properly off, not the capacitor's leftover voltage leaking through to the lantern. It should stay off until somebody has cranked the capacitor back to about 2 V, then come on by itself, with the lantern still connected.

The capacitor is a can with two solder pins, and it should sit on the board. I need two screw terminals from the crank box, which can push 3 A, and a USB-A socket for the 5 V, power only. Once it has stopped, please keep the drain under 50 µA. The kids will short that socket sooner or later, and it should survive.

A small light showing the output is on would be nice if it costs next to nothing. No microcontroller unless you really see a reason.
