# Quiet bench supply for one fieldbus segment

A plain 24 V supply can't run Profibus PA or Foundation Fieldbus H1 transmitters: it shorts out the signal. For our student test bench we need a small conditioner board. We have five weeks and about 20 euros a board.

**In:** 24 V +/-10 % from a cheap floating switching brick, on screw terminals. Assume 100 mV ripple and swapped wires.

**Out:** one two-wire segment on screw terminals, up to 350 mA for about 16 instruments. At full load we want at least 17 V from the lowest input. Cable is anything from a metre to a 300 m drum.

The signal is 31.25 kbit/s Manchester, up to 1 V peak to peak, on the same pair as the power. Across roughly 8 to 40 kHz the board should take less than 5 % off a properly terminated signal and add no more than 10 mV peak to peak of noise. Plugging in one more instrument must not set the segment ringing.

Students will short the output and walk away. It must survive that indefinitely at 40 °C without a fan, and recover by itself.

We also want two standard fieldbus terminators, each with its own switch, scope test points on the pair, and LEDs for power and overload.

All analog please, no processor. The output floats: neither wire may be tied to earth. Bench use only, no hazardous areas. Two layers.
