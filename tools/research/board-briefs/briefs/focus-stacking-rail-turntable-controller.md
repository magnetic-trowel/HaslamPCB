# Controller for a macro focus rail and specimen turntable

Our small motorised rail for photographing insects and minerals has always needed a laptop. The next version should run by itself: advance the camera a few micrometres, wait for the shaking to die down, take a picture, repeat. When a stack is finished it turns the specimen a few degrees and starts the next one. A full session can be 1800 pictures over three hours.

**Motors.** Two small bipolar steppers, 0.5 A peak per phase, about 7 ohms per winding, on 1 m plug-in leads. Only one moves at a time, slowly. The finest move is 2 µm, a small fraction of the 1 mm the rail travels per motor turn, so both must hold position through every exposure. Dropping the current to save power must not let the rail creep.

**Power.** USB-C, 5 V, from an ordinary power bank, never more than 1.5 A. Many banks switch off when little current is drawn for half a minute or so. Ours did that in the middle of a run of 30-second exposures, and the position was gone. That must not happen, but nor should we waste half the battery preventing it.

**Camera.** A 2.5 mm jack with separate focus and shutter contacts, each closed to the camera's common like a wired remote, a few volts and milliamps. Both need to be fully isolated from our electronics, because the camera is often also cabled to a computer or a flash.

**User.** One push-knob and a small display to set step, count, settling time, exposure time and angle. The display must go dark during exposures, and there should be a stop button that works at any moment. An end switch at each end of the rail.

The board sits in a hand-sized plastic case that must not get warm. Motor driver, microcontroller, display type and motor voltage are yours to choose.
