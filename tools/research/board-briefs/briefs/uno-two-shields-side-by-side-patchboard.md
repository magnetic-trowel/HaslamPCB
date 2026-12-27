# Side-by-side patch board for two Uno shields that won't share

For my mechatronics project I need a motor shield and a colour display shield on one Arduino Uno R3. Stacked, the display hides the motor terminals, the relays on another shield I tried hit whatever sits above, and three pins are claimed twice. Half my class has the same trouble, so I'd like a board we can all borrow.

It's a flat adapter that lets one Uno drive two standard shields lying next to each other. Each has its full set of sockets, including the 6-pin ICSP connector, because many shields take SPI from there and not from pins 11 to 13. Where the Uno goes, under one of the shields or in a place of its own, is up to you. I must still be able to get at its USB and power sockets, and nothing may touch the tall metal USB socket.

**Patching.** For each shield separately, every signal (D0 to D13 and A0 to A5) should be:

- straight through, with a jumper fitted, which is how the board arrives
- disconnected, with the jumper off
- sent to any other Uno pin, using an ordinary jumper wire

Some signals reach a shield in two places. On an R3 the I2C pins next to AREF are the same as A4 and A5, and the ICSP signals are the same as 11, 12 and 13. If I move one of these for a shield, both places have to move together, otherwise the conflict is still there. Reset and AREF can be shared.

SPI has to run at 8 MHz, the fastest an Uno can do, with both shields fitted and jumpers in their normal position. I know long branches and a poor ground path can spoil the clock edge even at that speed. Through a loose jumper wire I'd accept 1 MHz.

**Power.** I want to know how much each shield uses, and to keep the motor shield from resetting the Uno.

- Each shield's 5 V goes through its own link that I can pull out and replace with a multimeter.
- Either shield can instead take 5 V from a screw terminal fed by a bench supply, up to 2 A. That supply must never reach the 5 V of the Uno or my laptop, no matter which way the links are set. Connecting it backwards shouldn't destroy a shield.
- Each shield's VIN needs a link too, since some motor shields feed their motor supply into that pin.
- One small light per shield shows whether it has 5 V.

One thing I noticed on a breadboard: a shield with its 5 V removed can still half run, powered through its signal pins. I don't expect the board to prevent that, but print a warning beside the links so people don't trust the reading.

**Making it.** Two layers, and no microcontroller or active switching in the signals. We solder it ourselves, so through-hole or large surface-mount parts. Board price goes up with area, so please don't make it bigger than the shields and the patch area need. Give it four holes for feet, and it mustn't tip or flex when I press a shield in.

Around forty jumpers will be a mess unless the printing is good. I should be able to find "shield B, pin 10" at a glance with both shields plugged in, and change it without removing them.
