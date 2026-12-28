# Pocket load with a knob, for checking chargers and adapters

Half the "dead" equipment that reaches our maintenance bench has a tired power adapter. It reads 12.1 V on a meter and folds up the moment something draws an amp. I want a small box I can clip to any adapter or USB charger, turn a knob, and watch when it gives up. No screen, no firmware. Everybody here already carries a multimeter.

**What it does**

One knob sets a constant current from zero to 3 A, and the current stays put as the voltage moves. It should work on anything from 3 to 24 V. Three volts means at its terminals, at the full 3 A.

Two banana jacks take the supply under test. Two smaller sockets give 100 mV per amp for the meter. That reading must be the true current, within 1 % above half an amp, whatever the knob says. The knob scale can be rough.

**The 40 W ceiling**

At 24 V, 3 A would be 72 W, and I don't want a box that size. Above 40 W it should ease the current back by itself, so about 1.7 A at 24 V, and light a lamp so I know the knob is no longer in charge. It should not trip off or hunt. The case where someone leaves the knob at full and then plugs in a 24 V brick has to be survivable every time, so the limit can't take its time.

All of that heat goes into one small finned heatsink with a 40 mm, 12 V fan. Assume a 30 °C workshop and an hour at 40 W. Please show me the sum from the silicon to the air. Choose a transistor whose data sheet really allows steady current at 24 V: many modern ones are built for switching and fail this duty well inside their headline watts. If the fan stops or the vents are blocked, the load should shut itself down before anything cooks.

**Why the last one failed**

A colleague built one from a web circuit. It was fine on short wires, then on a metre of test lead it sang at a few hundred kilohertz and the meter showed nonsense. The leads add a few microhenries, and I have no idea what the output of a random adapter looks like. Ours has to be steady at any knob setting, with any supply, on leads up to a metre each way. It can be slow: a few milliseconds to settle is plenty.

Cheap chargers also drop out and restart when overloaded. When the voltage comes back, the load should return to its set current without a big overshoot.

**Mistakes to forgive**

Leads the wrong way round, for as long as it takes someone to notice, from a supply that can push 5 A. No current should flow when the box itself has no power.

**The rest**

It runs from its own 12 V plug-top adapter, with an isolated output, which also feeds the fan. The board should be no bigger than about 100 x 70 mm, with jacks, sockets, knob and lamp along one long edge or on the top face, and the heatsink where the fan can blow through it.

Mains supplies, batteries over 24 V and pulse testing are out of scope. USB chargers only need to give their plain 5 V; I have adapter leads for that.
