# Remote-switched crossed-loop active antenna head

In my suburban garden, shortwave reception is limited by the neighbours' switching power supplies. A small loop with its null turned towards the worst offender recovers far more than a long wire does. I need the electronics for the head of that antenna: one board in a weatherproof plastic box on the mast, where two crossed vertical loops meet.

Each loop is a single turn of aluminium tube, 1 m in diameter, with an inductance of about 3 µH. The board must offer four modes, selected from indoors:

- loop A
- loop B
- both loops together, for a diagonal pattern
- the two loops used as the arms of a short vertical dipole

A loop this small is almost a short circuit. Its reactance is about 1 ohm at 50 kHz and nearly 600 ohms at 30 MHz, and it gives a flat response only when the amplifier's input impedance is far below that reactance. The dipole is the opposite, ten or twenty picofarads that need a very high input impedance, and it uses the same metalwork. Serving both from one set of terminals is the central problem.

Performance I would accept:

- In the loop modes, response flat within 3 dB from 500 kHz to 30 MHz. Below that it may droop, but should remain usable to 50 kHz.
- Internal noise equivalent to about 0.7 µV/m in 1 kHz at 10 MHz with one loop.
- Output third-order intercept of +30 dBm or better into the matched load.
- Common-mode rejection of at least 40 dB at 10 MHz. I measured a cheap ready-made amplifier at 18 dB, and it turned the feedline into an antenna and filled in the null.
- VHF broadcast signals at least 20 dB below the shortwave gain. A transmitter 6 km away overloaded that same amplifier, which had its highest gain near 90 MHz.

A single shielded Cat5e cable, 30 m long with an RJ45 at the head, carries everything: the received signal as a balanced 100 ohm output on one pair, plus DC power and the mode selection. I shall build the indoor box with its balun, supply and switches to match whatever allocation of the other pairs you choose; please document it. The indoor supply is a linear one, 12.5 to 14.5 V. The head may draw 200 mA in total, which costs about 1 V in the cable if one pair carries it.

Mode selection must be plain DC levels. I do not want a processor, a clock or a switching converter anywhere in the head, since anything it radiates is a few centimetres from the loops. If the control wires break, it should fall back to loop A.

The box will sit in the sun and the rain, from -20 to 45 °C, sealed, with all of its heat kept inside. The loops bolt to the board on M4 hardware, two terminals per loop, and the cable leaves at the bottom. The loops will collect static in dry snow and large induced surges from nearby lightning, and my own 100 W transmitting antenna stands 15 m away. The input must survive all three without protection parts that generate intermodulation or upset the balance. A direct strike is out of scope.

Transistors, relays, transformers and board size are your choice, provided the parts are stock items needing no hand matching.
