# Fibre timing head for an unheated antenna hut

Our dishes are up to 10 km from the building with the good clock. This board sits in the hut, takes time off one strand of single-mode fibre, and gives the receiver beside it 10 MHz and a one-pulse-per-second tick. The far end is a White Rabbit switch, so it must speak that, through a standard 1 Gb/s bidirectional SFP.

The old box wandered nanoseconds between noon and midnight. I want the outputs to move less than 300 ps as the hut goes from -20 to +45 °C. A stored correction table is fine.

Outputs, both 50 ohm SMA: 10 MHz sine at +10 dBm, jitter under 5 ps rms from 10 Hz to 100 kHz, and a 3.3 V PPS with a clean edge. If the fibre drops, the sine carries on without a phase jump and a relay contact opens.

The receiver covers 1.2 to 1.8 GHz and shares the shelf. Gigabit logic has harmonics right there, and any cable can carry them out.

Power is 48 V DC nominal, 36 to 57 V at the board, down 40 m of buried cable that sees lightning nearby. Keep it under 10 W, no fan. Metal case, fibre and power at one end, SMAs at the other.

It must start by itself after a power cut at -20 °C. We'll port the open gateware; leave a way to load it.
