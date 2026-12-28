# Three-axis sawtooth driver for stick-slip piezo stages

The sample positioners in our scanning tunnelling microscope are home-made. Each axis is a sapphire slider held by friction against a small piezo stack. Extend the stack slowly and the slider rides along; snap the stack back and the slider stays where it is, because inertia beats friction. Repeat, and it walks across millimetres in steps of tens to hundreds of nanometres. To walk the other way, make the snap on the extension and the slow part on the return.

We have been doing this with an audio amplifier, which manages 35 V and is far too gentle on the snap. When the snap is slow the slider follows it home, and vertical axes that must lift a sample don't move at all. I need a board that does it properly.

The load on each axis is a stack of 150 nF, rated 0 to 100 V, on up to 2 m of thin coaxial cable. It moves about 9 µm over that range. One side of each stack is tied to the grounded stage. Requirements per axis:

- Sawtooth amplitude settable from 10 to 100 V, repetition from single steps to 1 kHz, slow edge in either direction.
- Fast edge 3 µs or better, 10 to 90 %, at full amplitude into the full load, rising or falling. I would like to be able to slow it to about 30 µs, since some stages prefer that.
- The slow ramp must be smooth. At 90 nm per volt, 5 mV is half a nanometre, so I don't want steps or converter ripple larger than that anywhere on the ramp.
- Between steps I sometimes use the same stack as a fine adjustment: hold any voltage from 0 to 100 V with less than 2 mV rms of noise between 0.1 Hz and 10 kHz.

A stack is a poor thing to abuse. It must never see more than about 110 V, nor go more than 10 V negative, and that includes ringing. A 150 nF load on two metres of cable, hit with a fast edge, is a respectable resonant circuit with very little to damp it.

Only one axis moves at a time, so expensive parts can be shared if you think that wise. The two that are not moving must stay at a steady zero while the third is snapping: a volt of disturbance on a parked axis shakes the sample.

As for scale: a full snap in a couple of microseconds is several amps, while the ramp at 1 kHz needs only about 15 mA. Each full cycle takes about 1.5 mJ from the high-voltage supply, so 1.5 W at 1 kHz, and practically none of that ends in the piezo. It becomes heat somewhere on your board, and I may leave an axis walking for ten minutes. Please choose deliberately where it goes.

The supply is a 24 V, 1 A bench adapter. Control is by USB from the lab computer: amplitude, rate, direction, number of steps, edge time, hold voltage. There should also be 5 V logic inputs for step and direction, on BNC or a small terminal, so our microscope controller can trigger single steps with less than 50 µs of delay. Any microcontroller will do.

While we image, the tunnelling preamplifier a metre away is measuring picoamps and shares the stage ground with this board. I would like an idle state in which the outputs are held firmly at zero, the high-voltage converter is stopped altogether, and the USB connection does not tie the computer's ground to the microscope's.

Then there is the matter of students. The outputs, and any reservoir behind them, sit at up to 100 V with plenty of peak current available. When the enable switch is turned off, the power is pulled, or an output cable is disconnected, the board's output pins should be below 30 V within a second. An output with nothing connected should refuse to energise. Note that a stack which is unplugged while extended keeps its own charge. We can fit a bleed resistor at the stage end if you tell us what value your ramp and your connection check can tolerate. Choose output connectors that can't be mistaken for signal ones, and give us a lamp that shows actual high voltage rather than the position of a switch.

A shorted cable will happen as well, usually at a connector, and usually during a walk. It should trip that axis and say so, and nothing should need replacing.

The board goes in a shielded box beside the vacuum chamber, at ordinary room temperature, no fan because of vibration. Put the three outputs along one edge and everything else on the opposite one. Size is not critical, though something like 160 x 100 mm fits the cases we stock. How you generate the ramp, whether the fast and slow edges use the same output stage, and how axes are selected are all yours to decide.
