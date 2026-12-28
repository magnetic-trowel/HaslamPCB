# Desk-size patchable analog computer for a differential equations course

The board is the front panel. Students push 2 mm patch leads into it, build an equation out of integrators and summers, and watch the solution on an ordinary oscilloscope: a decaying oscillator in week one, a predator-prey cycle by week five, a ball bouncing under gravity in week eight. We want twenty.

Computing elements, all at a machine unit of ±10 V:

- 5 integrators, each with an initial-condition input and two time scales about a thousand to one apart
- 4 summers; summers and integrators each have two inputs of weight 1 and two of weight 10
- 4 plain inverters
- 8 coefficient knobs, 0 to 1
- 2 four-quadrant multipliers, product divided by 10
- 2 comparators, each steering an analog changeover switch (this is what makes the ball bounce)
- several sockets each of +10 V and -10 V reference

An unpatched input counts as zero.

There are four modes: reset, compute, hold and repeat. In repeat the machine cycles by itself, with compute time adjustable from 10 to 50 ms and a reset short enough that the trace looks steady. On the slow scale a run lasts 10 s or more and the student may stop it at any instant to read values. The mode change must reach all integrators together. Two BNCs feed the scope's X and Y inputs, a third carries a trigger, and a built-in meter reads any chosen output or knob setting to 10 mV.

Accuracy: 1 % of full scale for every linear element, including a knob set to 0.500 on the meter and then plugged into any input. Multipliers may be 1 % after a one-time calibration. With nothing patched in, an integrator set to a one-second time constant should move less than 10 mV in a 10 s run, and in hold no more than 10 mV in 30 s. Remember that the fast scale has a thousand times less charge to work with, so a mode switch that is harmless on the slow scale can put a visible step at the start of every fast trace.

Now the reason we are not buying a bag of op-amps. Any output will be patched to another output, to a reference socket or to ground, and left there over lunch. That has to be harmless without a fuse to replace. It also has to stay local: with four outputs shorted at once, the untouched elements must not shift by more than 10 mV. Sockets will also meet a bench generator at up to ±15 V, sometimes with our power off. Every amplifier needs its own lamp that lights when it leaves the valid range and catches a brief overload in repeat mode.

Power comes from a certified 12 V DC, 2 A plug-in adapter; everything else is generated on the board. The scope is earthed. Any converter noise that reaches an output should stay under 5 mV peak to peak on a 20 MHz scope.

The panel should be no larger than about 330 x 220 mm, with sockets grouped so that each element reads as a block and leads don't cover the knobs. Sockets can be hand-soldered; the rest should be machine-assembled and made of ordinary parts, since we will repair these for ten years. If you use a processor for the timing and meter, keep it out of the signal path.
