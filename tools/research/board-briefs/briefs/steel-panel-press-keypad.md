# Twelve-key keypad behind a solid stainless sheet

On food plant control panels, the part that fails is always the buttons. Hot water gets in round the edges and membranes split. I want a keypad where the front is one unbroken stainless sheet and the board behind it feels the metal give when somebody presses.

I've seen this done with flat coils printed on the circuit board, which notice the metal coming closer. That's the way I'd like to go, with the coils part of the board itself.

The sheet is 0.5 mm 316 stainless, about 280 x 130 mm. There are two rows of six keys, each 30 mm across, on a 42 mm pitch. Between the board and the steel goes a plastic spacer with a round hole at each key, and I'll get that cut to whatever thickness you tell me. You can't shine a light through steel, so our panel shop puts one 6 mm glass strip, bonded and flush, between the rows. I need twelve lamps behind it, one per key, red or green, readable in a bright room.

By our sums a firm push of 5 N moves the middle of a key about 10 microns, less through a thick glove because the push is spread out. The key next door moves a bit too. I want a 5 N press caught within 100 ms, bare hand, wet or in a rubber glove, and only the key that was pressed.

Every night the panel gets hosed with water at 70 °C. The sheet warms in seconds, the board behind it takes minutes, and the steel wants to grow a quarter of a millimetre along its length. That can move it further than any finger does, and the jet itself lands with over 20 N. During the wash I'd sooner have no presses at all than wrong ones: it should work out for itself that it's being washed, tell the controller so, and come back on its own within a minute of the water stopping. The controller must also be able to lock the keys.

The keypad reports to the machine's controller over RS-485, Modbus RTU, up to 115,200 baud, on as much as 100 m of cable with several keypads on the same pair. Give me a way to set the address and the end resistor without a laptop. Power is the machine's 24 V, though some older ones are 12 V, so say 10 to 30 V at the terminals, with contactor spikes. All lamps on, I'd like it under 3 W.

There are usually motor drives in the same cabinet, a hand's width away. Between them, the board's supply and the dimmed lamps, a coil could easily see something that looks like a press. Neighbouring coils can upset each other too. I don't want to adjust keys one by one.

Everything goes on the one board, no bigger than the sheet less a 10 mm border all round. Coil side faces the steel, so nothing on that side may stand taller than the spacer allows. The back has 20 mm of room, for the pluggable terminals. It lives in a sealed housing, 0 to 60 °C in normal running, and I can coat the back.

Your choice of sensing chips, processor, coil shape and spacer thickness. If 0.5 mm steel or that pitch won't work, tell me before anything gets cut. The emergency stop is wired separately.
