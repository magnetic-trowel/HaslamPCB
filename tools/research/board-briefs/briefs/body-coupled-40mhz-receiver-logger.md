# Body-worn receiver for 40 MHz power carried over the skin

In published work, a 40 MHz transmitter on one wrist powers small gadgets elsewhere on the body. To repeat it, our lab needs a receiver we can strap on anywhere.

One electrode faces the skin. The other is a plate facing the room, and its stray capacitance is the only return path. All the board's copper is therefore part of the antenna, as is any cable or probe, so nothing may be wired to it during a run.

It should rectify the pickup, step a DC load from about 1 kΩ to 1 MΩ, find the peak and log the delivered DC power every few seconds for an hour. Expect 5 µW at the far ankle and up to 3 mW at a nearby finger. I want 5 % accuracy throughout.

The instrument may have its own small cell, but none of that energy may reach the harvested side. In a second mode, from 50 µW up, the harvest alone should blink an LED.

The matching must be retunable between wearers without soldering. A picofarad of diode or board capacitance matters.

Read out optically or after the run; no radio during it. Keep it within 45 x 35 mm and 10 mm thick with the cell, smooth on the skin side, with no DC path to the wearer even if a part fails. The electrodes are yours to design.
