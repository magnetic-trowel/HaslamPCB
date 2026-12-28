# Wall switch with no battery and no wires: one press, one radio message

The switch I'm building sticks to the tile, or to glass, and is powered by the finger that presses it. Inside is a small electromagnetic generator: the rocker snaps a magnet past a coil and out comes a pulse a few milliseconds long. This board turns that pulse into a radio message to a relay receiver we already have, up to 25 m away through two interior walls.

**The energy.** The generator is a ZF (Cherry) monostable type, 20.3 x 7.3 x 15.8 mm, joined to the board at its two coil contacts. It is rated at 330 µJ minimum per stroke, and that is what an ideal load would get. It gives one stroke on press and another, of opposite polarity, on release. Unloaded, the coil voltage goes well beyond what a 3.6 V chip survives. The first press after a year must work like any other.

**The message.** 868.3 MHz, 2-FSK, with about 10 dBm at the antenna. The useful content is 12 bytes: a four-byte serial number, a three-byte press counter, one byte for which key and whether it was pressed or released, and four bytes of authentication code. Preamble, sync and checksum come on top. Our receiver can be set anywhere from 50 to 250 kbit/s, so the rate is yours to trade between range and energy. I want at least three complete copies, spread irregularly over some 40 ms so that two switches pressed together don't wipe each other out. The lamp should respond within 100 ms of the click.

For scale, 10 dBm costs a typical sub-GHz radio chip around 50 mW while it transmits. Wake-up, crystal start and encryption come out of the same purse, ahead of the first bit.

**The counter.** It must never repeat, or the receiver will reject the switch as a replay, and it has to survive unpowered, for the generator's life of a million operations. The first prototype failed here: erasing one page of the microcontroller's flash took about as much energy as the whole press supplies.

**Keys.** There are two rockers side by side, each pressed at top or bottom, so four positions. The plastic closes one of four contacts on the board just before the generator snaps, and may let go of it again while the message is still going out. Release has to be reported too, because holding a key dims the lamp.

**Fitting it in.** The board is 40 x 40 mm at most and the whole mechanism, generator included, must stay within 12 mm of depth under the rocker plate. Lying flat, the generator covers a fifth of that area and is mostly steel, copper and magnet. The antenna has to be printed on the same board. Behind it there may be tile, glass, plasterboard or a damp brick wall, and each will pull its tuning differently. I accept less range on foil-backed board or a metal door frame, but not a switch that only works on the bench.

It lives at 0 to 50 °C in bathroom humidity. We need pads for programming and for feeding the board from a bench supply.

Radio, processor, rectifier, storage and regulation are open, as is the way the counter is kept. The receiver, the rocker plastics and the authentication scheme are ours. Two layers would suit the price, four if the antenna and radio really gain from it.
