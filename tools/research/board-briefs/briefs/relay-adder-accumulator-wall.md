# Wall-mounted 8-bit relay adding machine for a science centre

The last relay calculator on our exhibit floor died the way these things usually die: it worked for a term, then gave wrong sums about one time in fifty, and nobody could say which relay was at fault. I want its replacement right every time, and easy to repair.

What visitors do: set a number on eight toggle switches, press ADD, and it is added to a running 8-bit total. There is also a CLEAR button. Lamps show the switch bits, the carry into each bit, the total, an overflow, and which step of the cycle the machine is on. A selector picks hand-stepped (one press, one step) or free-running, with a knob from about one step a second up to ten. An addition may take several steps, but the sum has to be finished within its own step at top speed. I'd like the carry to be heard running up the board, so let it pass from relay to relay rather than settle all at once. The worst case is 1 added to 255.

The rule is that no semiconductor makes a logical decision. Adding, storing, sequencing: contacts and coils only. The step clock, power supply, lamps (LEDs) and coil suppression may be electronic. I expect somewhere around 50 to 60 small two-pole relays. Please pick a common 12 V signal type with a low-power coil, still sold by more than one maker in the same footprint, and put every one in a socket so a technician can swap it in a minute.

Power is a 12 V, 2 A plug-in adapter on a 3 m lead. By my sums 60 coils at 12.5 mA is 0.75 A, and with lamps we stay near 1 A. What worries me is the change, not the total. Dozens of coils can pull in or let go on the same step, and a relay holding a stored bit must not let go because its neighbours moved. Warm coils also pull in less willingly, and this runs all day behind a cover. It must come up cleared after a power cut, never half-set.

The other trap is timing. The total feeds the adder and the adder feeds the total, so if the store changes while it is still being read you get rubbish. Relays of one type differ by several milliseconds, contacts bounce, and whatever you fit to kill the coil kick makes the relay slower to release. I want the sequence to work with the slowest and fastest relay the datasheet allows.

On wear: we see up to 3,000 additions on a busy day, so close to a million a year. The coils and springs are good for that. Contacts are only rated for 100,000 to 300,000 operations at full load, so they must be switching very little, and must not take the coil kick.

For fault finding, print each relay's job and bit number next to it, and give me somewhere to put a meter probe on each carry and each stored bit without taking the board off the wall.

It hangs in a frame behind polycarbonate, so the board can be up to 400 x 300 mm. Lay it out so a visitor can follow it: bits in columns, lowest on the right, switches along the bottom. Two layers, please. Subtraction, memory and any computer connection are not wanted.
