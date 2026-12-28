# Pocket capacitor discharger with a lamp you can believe

The big capacitor in a dead switch-mode supply can stay charged long after the plug is out. Repairers empty it with a screwdriver, which bangs and pits the terminals, or a resistor on two wires, which gives no hint of when it has finished. We want to sell them a small tool that does it properly.

**In use**

Two insulated probes on short leads, touched to the capacitor either way round. A lamp comes on at once and stays on while there is anything to worry about. When it goes out, less than 10 V is left. No battery, no switch, no meter.

It should handle anything up to 450 V. The size we design around is 1000 µF, which at 450 V holds about 100 J. A plain resistor limited to 10 W at the start takes well over a minute on that. We want it done in about 20 seconds, still with no more than about 10 W at any moment. The lamp should look much the same at 400 V as at 20 V.

**Heat**

All of that energy ends up in the tool. One capacitor is easy. A repairer doing six in a row is less so, and the case is plastic with no vents. The outside should not pass 55 °C, starting from a 25 °C room.

**The mistake that will happen**

Sooner or later somebody will put the probes on a supply that is still plugged in, or straight on a 230 V outlet, and hold them there. The tool then has a source that never runs down. It must look after itself for as long as that lasts, and still work afterwards. If a part does fail, it fails without flame and without making the probes or case dangerous.

**The lamp must not lie**

This is the reason for the product. "Lamp out" will be read as "safe to touch", so we worry about every way it can go out early. If the tool protects itself by cutting the current when it gets hot, the lamp must keep showing that voltage is present. The same goes for a blown fuse, if there is one. One LED or one resistor failing open should not leave the tool dark on a charged capacitor either. We know a broken probe lead can't be shown by a tool with no power of its own. Our instructions will say that if the lamp never lit, you have learned nothing. If you see a cheap way to do better, tell us.

**Making it**

The board, with whatever carries the heat, goes in a tube-shaped case with 100 x 30 x 20 mm of room inside. The leads are soldered to the board at one end and the lamp shows at the other. Nobody can reach any metal once it is closed, but the spacing on the board still has to suit 450 V in a tool that lives in a dusty bag. Our own test house will check it against the rules for hand-held probes.

We'd like ordinary parts, two layers and no microcontroller. How the discharge is controlled, how the heat gets out and what the lamp is made of are up to you. Please send a short note of the voltage at which the lamp goes out, including the spread between units and temperatures.
