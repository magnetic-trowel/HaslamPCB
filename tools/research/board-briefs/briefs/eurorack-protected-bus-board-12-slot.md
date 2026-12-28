# Twelve-slot Eurorack bus board that isolates a bad module

Students at our teaching studio swap synth modules daily, and monthly a shorted or miswired one takes a whole case down mid-class. Finding it takes half an hour of unplugging. I want a bus board that drops the offender, tells me which slot it is, and keeps the other eleven playing.

The supply gives +12 V at 2 A, -12 V at 1.2 A and +5 V at 4 A, on screw or spade terminals. Each slot is a standard 16-pin Eurorack power header, shrouded. The CV and gate pins can stay unconnected.

What each slot needs:

- All three rails switched together. A fault on any one turns the slot off until I press its button.
- A trip at roughly 0.8 A per rail. The hungriest module draws 600 mA, and some have 470 µF on a rail, which must not count as a fault at switch-on.
- Current measured on each rail to about 10 mA.
- A light readable across the room: running, tripped, off.

The -12 V side worries me most, having the least to spare: a dead short has to be gone before the other slots see more than half a volt of dip. Some ribbons are crimped backwards, which on a 10-pin module swaps +12 and -12 and on a 16-pin one bridges +12 to +5 through the module. The board and the other slots must survive both.

Keep it quiet. Pitch is 1 V per octave, so 10 mV of ground shift is audibly out of tune. A 600 mA change in one slot shouldn't move the ground at any other by more than 2 mV, and scanning or display noise mustn't be audible. At most 100 mV may be lost to a slot at 600 mA.

At power-up the slots should come on in turn. I'd like readings and trip history over USB, and a warning when a rail's total nears the supply limit. Tripping mustn't depend on firmware, and a crashed processor must leave the audio running.

It mounts behind a single 84 HP row, so 420 mm long and 90 mm high at most, with buttons and lights reachable from the open back.
