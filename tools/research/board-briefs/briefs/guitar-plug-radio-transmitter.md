# Wireless guitar plug that feels like a cable

Could you design me the transmitter half of a guitar wireless? My mate is building the receiver.

I've owned two cheap ones. The first lagged enough that fast picking felt like playing through treacle, and the second had a faint whine behind every quiet note. I blame the radio: it sends a packet every millisecond or so, and that rhythm was getting into the input. You'll have the same problem: a high-impedance pickup signal about a centimetre from a 2.4 GHz antenna. With the guitar's volume at zero I want to hear a little hiss and no tone at all.

What goes in is a normal passive pickup. A single gently picked string is maybe 15 mV, but a hot humbucker hit hard can reach 2 V peak and I don't want that clipping. The input has to look like 1 megohm. A real cable also loads the pickup with a few hundred picofarads and takes the edge off the treble, so I'd love a way to choose between "short cable" and "long cable". Aim for 100 dB of dynamic range, 20 Hz to 20 kHz.

Audio is 48 kHz, 24-bit from the converter, and the whole trip from string to receiver output must stay under 4 ms, so no slow converter filters. My firmware uses Nordic's nRF52840 in its 2 Mbit/s proprietary mode, so please stay with that chip, bare or as a module. Uncompressed audio leaves no time for repeats, so I'll compress it lightly. Range is a 15 m stage full of phones and Wi-Fi, with my body in the way.

It runs from a small Li-ion cell, about 200 mAh, and must last 8 hours of playing. USB-C charges it and loads firmware; I won't play while charging. One button, one two-colour LED, and it should sleep at under 10 µA when I forget to switch it off.

The case is about 55 x 30 x 15 mm inside, cell included, with a standard 6.35 mm mono plug out of one short end. That plug gets knocked, so don't let the solder joints take the load. It's also an accidental antenna, so think about where the real one goes.
