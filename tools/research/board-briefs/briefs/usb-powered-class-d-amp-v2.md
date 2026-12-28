# USB speaker amplifier for music practice rooms

I look after the practice rooms at a music school. Each room has a computer and a pair of old passive bookshelf speakers, and I want one small box that joins them: USB in, speaker wires out, and an FM radio built in. Students play along with backing tracks, so it needs to be clear and quiet, not loud. I will build twenty.

The speakers are 4 ohm, about 86 dB for 2.83 V at 1 m, and rated for 15 W. I want 2 W per channel into them, both channels at once, with a sine wave and before audible clipping. Each speaker has 2 m of ordinary two-core wire, and neither side of a speaker is grounded.

Power and audio come through a single USB-C socket from the computer. The better computers offer 5 V at 1.5 A or 3 A there, and I accept anything down to 4.6 V at the socket under load. Some older ones have only a 500 mA port through an adapter cable; on those it must play quieter rather than brown out and drop off the computer. The radio must also play from a USB-C phone charger with no computer.

It should appear as a standard stereo USB audio device at 48 kHz, 16 bit or better, with no driver, and sleep when the computer sleeps unless the radio is playing. There is one volume knob, which has to work whatever the computer's own volume is set to, and one status LED. The radio covers 87.5 to 108 MHz in stereo, with a button for radio or computer and two for tuning up and down, and it remembers the last station. No thump in the speakers when the cable goes in or comes out.

Students sit half a metre from the speakers, so hiss matters: I want less than 100 µV of A-weighted noise at the speaker terminals with nothing playing, and distortion under 0.1 % at 1 W and 1 kHz.

The cheap amplifier we tried first had two faults. It whined faintly, and the whine changed when the mouse moved: the 5 V and ground from a computer are dirty. It also put hash on a portable radio across the room: it switches at hundreds of kilohertz with nanosecond edges, and the speaker wires make a fine aerial. Here the radio is on the same board, with a 75 cm telescopic whip. A station that gives 50 µV at the aerial terminal should come in as cleanly at full volume as at low volume, anywhere in the band.

The board goes in a plastic box without vents, in rooms that reach 35 °C, and may play for hours. It can be up to 90 x 45 mm, with 20 mm clear above it. The USB socket goes in the middle of the long rear edge with a two-way screw terminal for each speaker on either side of it. The volume knob goes at the left end of the long front edge, seen from the front, with its shaft through the panel, and the LED in the middle of that edge with the three buttons beside it. The whip connects at the right-hand end.

Four layers and parts on both sides are fine if they make it quieter. The USB audio chip, the tuner, the amplifier, any output filtering and how the knob acts on the sound are your choice.
