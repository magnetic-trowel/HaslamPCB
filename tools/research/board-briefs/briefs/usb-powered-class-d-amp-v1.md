# USB speaker amplifier for music practice rooms

I look after the practice rooms at a music school. Each room has a computer and a pair of old passive bookshelf speakers, and I want one small box that joins them: USB in, speaker wires out. Students play along with backing tracks beside a drum kit, so it needs to be clear and loud. I will build twenty.

The speakers are 4 ohm, about 86 dB for 2.83 V at 1 m, and rated for 15 W. I want 10 W per channel into them, both channels at once, with a sine wave and before audible clipping. Each speaker has 2 m of ordinary two-core wire, and neither side of a speaker is grounded.

Audio comes through a USB-C socket from the computer. Computers do not give out that much power, so power comes through a second USB-C socket from a 65 W USB Power Delivery charger, at 20 V. Some rooms may end up with a smaller charger that offers only 5 or 9 V; on those it must play quieter rather than brown out and drop off the computer.

It should appear as a standard stereo USB audio device at 48 kHz, 16 bit or better, with no driver, and sleep when the computer sleeps. There is one volume knob, which has to work whatever the computer's own volume is set to, and one status LED. No thump in the speakers when either cable goes in or comes out.

Students sit half a metre from the speakers, so hiss matters: I want less than 100 µV of A-weighted noise at the speaker terminals with nothing playing, and distortion under 0.1 % at 1 W and 1 kHz.

The cheap amplifier we tried first had two faults. It whined faintly, and the whine changed when the mouse moved: the 5 V and ground from a computer are dirty. Here the charger brings its own noise and a second ground. It also put hash on a portable radio across the room: it switches at hundreds of kilohertz with nanosecond edges, and the speaker wires make a fine aerial.

The board goes in a plastic box without vents, in rooms that reach 35 °C, and may play for hours. It can be up to 90 x 45 mm, with 20 mm clear above it. The two USB sockets go in the middle of the long rear edge with a two-way screw terminal for each speaker on either side of them. The volume knob goes at the left end of the long front edge, seen from the front, with its shaft through the panel, and the LED in the middle of that edge.

Four layers and parts on both sides are fine if they make it quieter. The USB audio chip, the amplifier, any output filtering and how the knob acts on the sound are your choice.
