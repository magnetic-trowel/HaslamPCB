# Game board that knows which piece is on each of 64 squares

Most sensing game boards only know that something is on a square. This one, for the tabletop games I design, has to know which piece it is. The circuit board is the board: 8 x 8 squares on a 40 mm pitch, a printed 13.56 MHz coil in each, and a light at every corner of the grid to show legal moves. The game itself runs on a PC or tablet; this is a USB peripheral that reports positions and takes light commands. The first run is 20 units for playtesting, fully assembled by the board house.

There are up to 32 pieces. Each has a 28 mm base with a 25 mm round ISO 15693 sticker tag under it, and no metal. A 2 mm acrylic sheet covers the board, so tags sit 3 to 4 mm above the copper. Players are sloppy. A piece whose centre is within 8 mm of the middle of a square must be read there, at any rotation. One straddling a line may be reported as "unclear", but never on the wrong square and never on two.

A lift, a placement or a swap should be reported within 300 ms with all 32 pieces standing. From power-up, or after someone sweeps the board and sets it up again, I can wait 1 s. Be aware that one complete ISO 15693 identification takes about 6 ms on air, plus the time the tag needs to wake once the field appears.

The lights are 81 RGB LEDs, individually controlled, seen through the acrylic. Dim is fine, we play indoors, but I don't want flicker or wrong colours while the coils are being scanned. At full white they would want nearly 5 A. The board has to work completely from an ordinary 500 mA USB port with the lights held back, and may use more light when the source offers 1.5 or 3 A. It must not be able to overload the port even if the firmware has crashed.

USB-C goes in the middle of one side: 5 V, full-speed data, showing up as a serial port without a driver, with firmware updates over the same cable. Each of the two players gets a push button at their side. There is no battery, and no radio besides the coils.

The playing area is 320 x 320 mm and the whole board can be at most 350 x 350 mm, if you want the margin for electronics. The top has to be flat for the acrylic, nothing above 1.2 mm. Underneath there is 6 mm inside a wooden frame. It needs support near the middle or it will sag under a leaning elbow, and those screw holes can't take the place of a light or cut a coil.

We built a 3 x 3 trial and learned a few things the hard way:

- Coils that weren't selected still soaked up the field. The neighbour read the piece, and the centre square had less range than the edges.
- Range depended on how far a square was from the reader chip. On the full board a corner can be 400 mm away, and all 64 squares have to behave alike without trimming by hand.
- Our supply copper made closed loops around some squares and killed them. A large copper area under a coil does the same. The LED supply and data still have to reach 81 points spread right across the field.
- Steps in LED current showed up as noise in the tag replies.

How you select coils, what the idle ones do, the coil shape, and whether there is one reader or several are all open. So are the presence sensing, the processor and the LED type. I only ask that the reader chip is one JLCPCB stocks. Two layers would be welcome at this size; go to four if the coils need it. I don't need to write to the tags, just read their unique numbers, and the game software and the frame are my problem.

I'll call it done when 32 pieces, placed carelessly but within that 8 mm, give a thousand full-board reports in a row with nothing missing and nothing on the wrong square, whichever USB source is plugged in.
