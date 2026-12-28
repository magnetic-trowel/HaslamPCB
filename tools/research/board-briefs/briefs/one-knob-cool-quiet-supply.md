# One-knob quiet supply that never runs hot

Most days on the bench I want one clean voltage at a few hundred milliamps and nothing else: no display, no menus, no fan. This is a small block with a knob marked from 3 V to 15 V, good for 0.5 A at any setting, fed by an ordinary 24 V, 1.5 A desktop brick.

A plain linear regulator would be quiet enough, but at 3 V and 0.5 A it burns more than 10 W. A plain switcher runs cool and leaves its ripple all over the preamps and sensor boards I'm testing. So I want both: a switching stage that follows the knob and sits a volt or two above a linear stage, which does the cleaning.

What I need at the output:

- under 2 mV peak to peak of ripple and noise in a 20 MHz bandwidth, at any setting, at 0.5 A
- no more than 20 mV of change from no load to full load
- turned down with nothing connected, it follows within about a second, so I don't meet a 3.3 V board with what is left of 12 V

The part to think about is a short circuit, which on my bench is a weekly event. If I short the output at 15 V, the linear stage suddenly has the whole difference across it while the switching stage is still sitting high. It has to survive that every time, for as long as I leave the clip lead there, and come back when I take it off. How it protects itself is up to you. It may limit the current or switch off and retry, and I don't mind where above 0.5 A it steps in.

Heat at full load should stay around 2 W, spread into the board, with no bolt-on heatsink. The knob and a pair of 4 mm sockets go along one long edge, the 24 V barrel jack on the opposite one. Up to about 100 x 60 mm, on two layers.

Which regulators, how the tracking is done and the switching frequency are yours.
