# Eurorack bus checker, no batteries, no firmware

A bus tester that lies is worse than none. My old one, three LEDs on some stripboard, once lit up happily on a rack whose -12 V was sitting at -9. Now it has died, and I want a proper replacement for the power table at a small synth meet, to plug in before anyone risks a module.

It plugs in like a module does, on the end of the owner's ribbon, so it tests the cable as well as the bus board. It needs one 10-way and one 16-way header with the usual Eurorack pinout.

For each of +12 V, -12 V and +5 V I want to see at a glance: good (within 5 %), present but wrong, reversed, or missing. Plenty of racks have no +5 V, so that one missing isn't a fault. I also want a warning if a supply voltage has turned up on the CV or gate pins. Pick a colour scheme that people can read without a manual and that doesn't depend only on telling red from green.

There's no battery and no micro. It lives off whatever it is testing, and that's the awkward bit: it has to tell the truth when only one rail is alive, whichever one that is, or when the ribbon is on backwards. A dark board must only ever mean a dead bus (nothing above 3 V anywhere), and a false green is the worst thing it could do. Think through the flipped 16-way cable: several of the pins you'd call ground then land on +12 V, +5 V and CV, so a careless tester becomes the short circuit itself, on a supply good for 2 A or more.

Any pin should survive 30 V to any other pin, either way round, for as long as someone leaves it there.

Add a push button that loads each healthy rail with about 100 mA, so a tired supply shows itself on the same LEDs. That's nearly 3 W. Somebody will lean on the button for minutes, so nothing should fail or burn a finger. On a miswired bus the button should do nothing.

Pocket sized, two layers, parts on one side if possible, with meter test points.
