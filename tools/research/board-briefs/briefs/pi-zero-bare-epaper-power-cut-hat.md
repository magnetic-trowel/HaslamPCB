# Pi Zero board for bare e-paper panels in picture frames

We make small runs of wooden picture frames with a Raspberry Pi Zero 2 W and an e-paper panel inside. We'd like to buy bare glass and put everything it needs on one board that plugs onto the Pi, in the Zero's 65 x 30 mm outline with its mounting holes.

The panels are black-and-white and three-colour SPI types from 2.9 to 7.5 inch, all with the common 24-pin, 0.5 mm flex tail. The controller on the glass runs from 3.3 V and makes its own drive voltages, roughly plus and minus 20 V, but needs an external boost stage beside the connector. Panel makers specify one of two current-sense resistors for that stage depending on the panel. We must be able to choose between them at assembly without soldering.

**Dead between pictures.** A frame redraws a few times a day, and the makers warn that a panel left with its high voltage up is damaged for good. We've lost two that way when a script crashed mid-update. So after each picture the board should remove power from the panel and its boost completely, under 10 µA from the Pi's 3.3 V. If the software hangs, it should do so without help after about two minutes. The slowest panels we use take about 30 seconds to redraw, so that never interrupts a good update.

Watch the signal lines. With the panel's supply off, the Pi's pins can still feed it through the data lines. The drive voltages should also be gone within a second or so of switching off.

**Fitting it in.** The glass lies on the frame's front, the Pi sits behind it, and the tail folds back round the edge into our board. The tail must come in from a long edge without crossing the header. Some tails arrive with contacts up and others down. We have 6 mm above the board.

Please make it a proper HAT+, with the ID memory. On newer Pis, 5 V can be present while 3.3 V is off. The microSD, HDMI and USB sockets must stay usable.

Two layers, please. Which Pi pins you use, how the power is cut and how the timeout works are up to you.
