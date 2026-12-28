# Two-computer controller for a mountaintop repeater

Our repeater site is a day's walk from the road, and twice now we have made that walk to press reset. I want a carrier board with two Raspberry Pi Compute Module 5s (eMMC versions, our software is already on them) and a small independent referee that decides which one is in charge. If the active module hangs, crashes or loses its supply, the other should own the site within two seconds, and the transmitter should be unkeyed within one.

What the active module controls, all shared between the two:

- the repeater radio: receive and transmit audio, 300 to 3000 Hz at around 0.5 V RMS, a carrier-detect input, and an open-collector transmit key sinking up to 100 mA at 15 V
- four relay contacts, 2 A at 15 V, for site loads; one of them feeds the microwave link's router
- two RS-232 ports, to the solar charge controller and the radio
- one Ethernet socket to the microwave link; 100 Mbit/s is plenty

The relays should hold their state through a changeover. If the router drops out every time control moves, we lose sight of the site exactly when we need it.

Power is a 12 V LiFePO4 bank on solar, 11 to 15 V at the board, with a long cable to the panels and a tower that attracts lightning. A module idles near 400 mA at 5 V, works at around 900 mA, and can want 2.5 A for moments. With one working and one waiting I'd like the whole board under 10 W. In a bad December I want to park the standby module nearly off and have the referee boot it when needed, accepting a minute's wait.

The physics that bites here is shared wiring. A CM5 with no 5 V must not have voltage on any of its pins, and a dead module sitting on a common line can hold that line down through its own protection diodes. Assume any one module, its converter or its storage can fail in any state: shorted, half-booted, or running and talking nonsense. None of that may pull down the other module, the shared outputs or the referee.

Three rules for the referee. Both modules must never drive the outputs together, even briefly. Transmit is cut off in hardware after three minutes of continuous keying, no matter who asks. Either module may request a power-cycle of the other, but remember that the one that has lost its mind will ask too. I would prefer a referee without firmware. If you use a tiny microcontroller, tell me what happens when that hangs. A physical A / B / automatic switch overrides it, and I want to see who is in charge from LEDs and read it from both modules.

Whoever does go up there will have cold hands, so one module must be replaceable while the other keeps the site running, with a clear way to make that half dead first.

The steel box allows 220 x 150 mm, with all field wiring on one long edge on pluggable terminals, apart from Ethernet. It sees -20 to 50 °C and has no fan. The radio's transmitter is in the same cabinet.

How the Ethernet and audio are shared, and how the referee judges a module healthy, is up to you.
