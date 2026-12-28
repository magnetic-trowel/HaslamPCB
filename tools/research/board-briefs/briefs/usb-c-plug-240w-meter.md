# A 240 W power meter that fits inside a USB-C plug

I need an instrument that is always present because it is part of the cable. Our repair bench measures chargers, phones and laptops all day, and the inline meters we own stay in drawers. This board lives in the plug shell of a USB-C charging cable and shows volts, amps, watts and accumulated watt-hours on a small display.

At one extreme is a sleeping phone taking a few milliamps at 5 V; at the other, a laptop drawing 48 V and 5 A for hours. I would like current to within 2 mA below 200 mA and within 0.5 % above 500 mA, voltage within 0.5 %. Either end of the cable may be the source, and I want to see the direction.

Two effects spoil this measurement, and both come from the meter itself. First, it adds resistance. I can accept 10 milliohms in total, supply and return together, excluding the plug contacts; that is already 50 mV and a quarter of a watt at full current. The sense element can only be a small part of it, which makes 1 mA a signal of a microvolt or two, a few millimetres from copper carrying 5 A and warming up. If the reading creeps as the plug warms, it has failed. Second, the meter feeds itself from the bus, and at 5 V its own consumption can exceed that of the phone under study. The displayed current must exclude it, whichever end is the source.

The bus sits anywhere from 4 V, on a sagging cable, to just over 50 V, with spikes above that when a loaded plug is pulled out. The display and electronics need perhaps 15 mA at 3.3 V. Dropping 48 V linearly would release about 0.7 W inside a sealed shell that people hold, which is not acceptable. The shell surface should stay within 25 °C of the room at 5 A.

On one end of the board is a USB-C plug rated for 5 A and 48 V operation. The other end takes the solder joints of the cable: supply and return conductors, CC, VCONN and the USB 2.0 pair (480 Mbit/s). The last four pass straight through. The cable's identity chip is in the far plug, already moulded, and negotiation must proceed exactly as if my board were absent.

My aluminium shell gives an envelope of 12 mm by 32 mm for the board, excluding the plug's nose, and 6 mm of total height, display included. The display lies flat over the electronics on its flex tail. A bare 0.91 inch, 128 x 32 monochrome glass is about the right size unless you know a better one. One small button changes the page and, held down, clears the energy total. The firmware is ours; leave us a means of programming and calibrating the finished board before the shell is closed.

Consider the plug end carefully. Its contacts are on a half millimetre pitch, with 48 V close to CC, which expects no more than 5 V or so. A stray strand where the cable is soldered should not be able to put 48 V on a laptop's CC pin.

The microcontroller, the measuring method, the supply and the division of parts between the two faces are open. I do not need logging, wireless or protocol decoding. If the width proves impossible, tell me which requirement drives it before widening the board.
