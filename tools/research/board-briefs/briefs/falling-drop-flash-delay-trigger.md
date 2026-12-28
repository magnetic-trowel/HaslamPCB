# Drop-triggered delay box for flash photography

A splash is over before anyone can press a button. This box watches for a falling drop with an infrared beam, waits a set time, then fires an ordinary flashgun. The camera shutter is held open in a dim room, so the flash decides the moment.

**Sensing.** The emitter and detector sit either side of a 10 cm gap, each on a 1 m lead with a small plug. A 4 mm drop that has fallen 30 cm is moving at about 2.4 m/s, so it shades the detector for under 2 ms, and only partly. The room isn't black: a tungsten or LED modelling lamp may be on nearby, adding steady light and mains-rate ripple. A sensitivity knob is fine, but it shouldn't need touching for every shot. An LED that shows the beam is aligned would help.

**Delay.** One knob, 1 to 300 ms, usable at both ends. From one shot to the next at the same setting we want the flash within 0.2 ms, which is about half a millimetre of fall. The absolute scale can be 10 % out; people adjust by eye.

**One flash per press.** The user presses Arm, the next drop fires the flash once, and nothing more happens until Arm is pressed again. Splashes, the flash's own burst and switching the box on must not fire it.

**Flash side.** A two-pin lead to the sync contact. Old guns can have up to 300 V on it, either way round; modern ones have about 5 V and a feeble pull-up. Both should fire without a selector. The old ones dump a small trigger capacitor through our switch, amps for a few microseconds. The user has wet hands and holds the sensor leads, so the flash contact must be properly isolated from everything else.

It runs on AA cells, two to four as you see fit, for at least 20 hours switched on, with the timing unchanged as they run down. No microcontroller, please: customers like being able to follow the circuit. Knobs, button and lights go on one face of a hand-sized plastic box; the rest is yours.
