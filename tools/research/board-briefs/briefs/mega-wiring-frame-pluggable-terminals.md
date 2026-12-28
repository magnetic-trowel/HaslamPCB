# Mega wiring frame that does not shake loose

Our greenhouse project at college runs on an Arduino Mega 2560 with about fifty wires pushed into its sockets. Every time somebody moves the box, one falls out and we lose an afternoon. The screw-terminal shields you can buy are gripped only by their pins, so they work loose too.

I'd like a larger board that carries the Mega as well as wiring it. The Mega's sockets face upwards, so I think the board has to plug in from above with the Mega bolted beneath it, but show me if there's a better way. It needs its own mounting holes, and neither pulling a cable nor pressing on a terminal should load the header pins.

Every Mega pin should reach a pluggable screw terminal, 3.5 mm pitch or close to it, for wire up to 1 mm². That's 70 signals plus reset, the reference and the supply pins. Arrange them in an order that makes sense to someone holding a wire, with the pin name readable beside each once the plugs are in. Put a ground and a 5 V terminal within easy reach of every few signals.

The sensors' 5 V comes from a separate 5 V, 3 A supply, because they take too much for the Mega. Split it into four groups of up to 500 mA, each with a fuse that resets itself and a light. At full load, lose no more than 0.25 V between the supply input and the terminals. If someone shorts one group, the others may dip for a moment but must recover without being touched. Keep this supply apart from the Mega's own 5 V, so it can't feed the laptop on the USB port.

Ordinary shields still have to stack on top. Ours is the Ethernet one, which takes its data from the small six-pin header near the middle of the Mega, not only from the edges. The USB socket, power jack and reset button must stay usable, and the USB socket is tall enough to hit a board above it.

There's 200 x 130 mm in the box. Two layers, please, and through-hole wherever possible, since we'll solder it ourselves.
