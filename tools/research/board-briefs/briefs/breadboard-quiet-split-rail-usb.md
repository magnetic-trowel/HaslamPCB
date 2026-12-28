# Quiet ±12 V for a breadboard, from USB-C

Every op-amp experiment on my bench starts with hunting for a split supply. I want a small board that straddles one end of an ordinary 830-point solderless breadboard, pushes into the power strips on both sides and makes +12 V and -12 V from a 5 V USB-C socket. One strip pair gets +12 V and ground, the pair on the other side gets -12 V and ground.

Each rail should give 100 mA, both at once, within 2 % of nominal. By my sums that takes roughly 0.7 A from the USB side, so full output is only expected from a port that offers 1.5 A or more. On a port limited to 500 mA, 60 mA per rail is enough, and a light should tell me which case I'm in. Overloading it should never make the port drop out and retry in a loop.

The reason to build this rather than buy a converter module is noise. I work on microphone and sensor preamps, and I want less than 100 µV RMS from 20 Hz to 20 kHz on either rail, plus no more than 2 mV peak to peak of switching residue seen on a 20 MHz scope. That has to hold at 5 mA as well as at 100 mA. Many converters save power at light load by switching in bursts, and the bursts land right in the audio band. The breadboard's ground strip also carries whatever current the board lets out through its pins, so a clean reading on the board itself proves little. I will measure at the strips.

Jumpers slip. Either rail shorted to ground, or +12 V shorted straight to -12 V, must do no harm for ten minutes and clear by itself. Think about where the heat goes in that state, because it is far worse than normal running and my fingers will be nearby. The rails should also rise together and never swing to the wrong polarity, since that is how op-amps get killed.

Breadboards differ a little, so tell me which pin positions you assumed. The USB socket faces outward, off the end, and the board must not cover more than the first few rows. Converter and regulator choice is yours.
