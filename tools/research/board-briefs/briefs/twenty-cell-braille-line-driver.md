# Driver for a 20-cell piezo braille line, powered from USB

New braille displays cost more than many of their readers can pay, so our workshop mends old ones. We have good 8-dot piezo cells but no electronics for them. We need one board that drives a line of 20 cells from a computer's USB port.

Each dot is a bimorph reed that we have measured at close to 20 nF. It stands up at 200 V and drops at 0 V, always with the same polarity, and must never see more than 230 V. That makes 160 independent outputs, plus a common wire per cell. Cells sit at 6.42 mm pitch, so the line is 128 mm long. They stand just off the board's front edge, and we solder their wire leads by hand.

A new line of text should be settled within 150 ms of arriving, of which the reeds themselves take about 25 ms. A fast reader may change the line five times a second for minutes. Every dot rising together has to work from an ordinary 500 mA port. When the computer sleeps, the high voltage goes off and the board respects the USB suspend limit.

Behind each cell is a small cursor-routing key, and there is a panning key at each end: 22 in total, on this board. The computer should see a standard USB HID braille display. Keys must not register falsely while dots are switching a few millimetres away.

A reader's fingers rest on this line all day, sometimes damp, and dust and skin oil work their way down past the pins. Leakage or a tracked path between neighbouring outputs would move the wrong dot; a path to the keys or the USB shell would be worse. The reeds and the supply hold charge, so everything must fall below 30 V within two seconds of unplugging, even if the processor has crashed. Store no more energy at 200 V than the job requires.

The case leaves 150 x 70 mm for the board, with USB-C on the left end. It must be silent: no whine from the supply while the text is still.

The high-voltage drivers, processor and supply scheme are your choice. We can source driver chips ourselves if stock is thin.
