# Four-port USB controller for IBM 3270 coax terminals

Four working IBM 3270-type terminals go on public exhibition at the end of term. What we lack is the refrigerator-sized controller they used to plug into. We want a USB board that plays that role. Our laptop software handles the screens; the board handles the line.

Each terminal gets its own BNC, normally with its own run of 93 ohm RG-62. The line carries Manchester data at 2.3587 Mbit/s, half duplex. The controller always speaks first, and the terminal's answer can begin a few microseconds after we stop, on the same wire. The board must build and check frames itself (10-bit words plus sync and parity, with deliberate code violations marking start and end), because USB is far too slow to react. It should buffer at least one full screen, about 2,000 words, per port. Full-speed USB is enough.

We can't use the original National line chips. They are long discontinued, and the salvaged ones we bought were half dead. Everything on the board should be something we can order today.

The front end is the hard part. One terminal sits on a 3 m patch lead. Another is across the building on twisted pair with baluns, and we'd like to reach the 1.5 km the system originally allowed. At that length the cable takes off roughly 20 dB, and takes more from the fast parts of the waveform than the slow ones, so edges arrive smeared as well as small. The same receiver has to accept both cases without anyone turning a trimmer, right after our own transmitter has been shouting on that line.

The terminals are mains powered from different circuits, so coax shields will not be at the same potential. No shield may be tied to the laptop's ground or to another port's shield, and a static hit on a BNC should not kill anything.

Power is USB only, 500 mA at most. We need activity and error LEDs per port, and firmware and logic we can update over USB. The BNCs go along one edge, spaced for fingers.

Parts and board should come to about 80 euros each for five. Two layers if it works. There is time for one respin, not two.
