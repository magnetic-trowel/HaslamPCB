# Six-axis CAD knob with the sensing coils etched into the board

I'm building a desktop controller for CAD users. You push, pull, tilt and twist a sprung knob and the model on screen moves the same way. The knob carries three brass discs that hang just above a circuit board in the base, and I want coils etched into that board to sense where the discs are. A small microcontroller turns the readings into six axes and sends them over USB. I need that board, one per unit, for a run of a few hundred.

The printed enclosure and the knob already exist, so the mechanics are fixed:

- The board is round, 80 mm across, on three M3 screws on a 74 mm circle, each midway between two discs. An 8 mm centre hole clears a nylon stop post.
- The discs are 18 mm in diameter and 1 mm thick, centred 22 mm from the middle and 120° apart. At rest they float 1.5 mm above the board, and they travel up to 1 mm in any direction.
- Within 34 mm of the centre the top must be bare board, or the discs hit it. Parts go underneath, up to 8 mm tall.
- A 3 mm steel ballast plate sits 12 mm below the board. Without it the thing slides around the desk. I can lower it another 3 mm if you show me it matters, but I can't lose it.
- USB-C faces out at the rim, 20° clockwise from one of the screws seen from above.

Two buttons in the enclosure arrive on 100 mm wires and need a small keyed connector. I'd also like one dim LED at the rim, and a way to program and debug the board with the base plate off. It runs from USB power, under 100 mA.

How the coils are arranged is your problem, and the interesting one. Whatever you choose has to tell lift, tilt, sideways movement and twist apart from three discs. On the bench I put two coils side by side under a disc and compared them, using a TI LDC1614, and that looked promising. I'd be happy to stay with that chip, but I'm not tied to it or to the arrangement.

What the user notices is this:

- The view has to follow the hand, so at least 100 complete reports a second.
- It mustn't shimmer when zoomed in with the knob at rest. By my estimate that means noise below about 2 µm of disc movement.
- It mustn't creep while someone holds a steady push. Firmware re-zeroes when the knob is untouched but can't do that during a push, so I'd like less than 10 µm of drift over ten minutes, once it has been plugged in for a minute.

Firmware can calibrate out anything fixed and repeatable, including some mixing between the axes. It can't correct for things that move, warm up or wander, and every piece of metal near the coils is part of the reading: the steel plate, the screws, the USB shell and your own copper. A similar open design also found that its coils were too lossy for the converter to keep running once it was scanning several of them. Please show me, with numbers, that yours have margin with a disc at its closest.

The other worry is static. People will walk across a carpet and grab a knob whose discs hang half a millimetre from the coils at full push. A spark must not kill anything, and the device should recover without being unplugged.

Our HID and solver code is written for STM32, so please pick one with USB and at least 128 KB of flash. The USB stack alone overflowed the 16 KB part we tried first.

I'd like all the parts on one side for assembly. I expect four layers. If two would do, say so and tell me what we'd give up.
