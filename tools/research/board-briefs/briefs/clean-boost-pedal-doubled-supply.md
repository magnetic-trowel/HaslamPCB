# Clean boost pedal that doesn't run out of room at 9 volts

You know how my boost goes crunchy when I dig in? I finally did the sums. A hard strum on my humbuckers peaks at 600 or 700 mV, and with 20 dB on top that is 6 to 7 V peak. A 9 V pedal can't swing that far. So I'd like one that makes about 18 V for itself from the normal pedal supply, and stays clean to 7 V peak into the next pedal or an amp, 10 kilohms at worst.

One knob, 0 to 20 dB, flat across the guitar's range. One footswitch, one light. The input has to look like 1 megohm or the top end goes dull, and with the pedal off it mustn't load the guitar any more than that either.

Two things I'm fussy about:

**Noise.** You'd be putting a switching voltage doubler a couple of centimetres from a megohm input with ten times gain after it. I don't want to hear it, and that includes the whistle you get when two pedals' clocks sit a few kilohertz apart and beat. At full gain, with 10 kilohms across the input, I'm hoping for under 3 µV of noise referred to the input, 20 Hz to 20 kHz.

**Pops.** Stepping on the switch has to be silent, at any knob setting. Whether it's a true bypass or a good buffer I leave to you. If the power dies mid-song I'd love the guitar to still come through, but tell me if that costs too much.

Power is the usual 2.1 mm barrel, centre negative, 9 V, often from a cheap noisy adapter shared with other pedals. Keep it under 25 mA with the light on. Someone will plug in an 18 V or a centre-positive supply one day, and it should survive both. No battery.

It goes in a Hammond 1590B, which is 107 x 55 mm inside and 27 mm deep, with the jacks, knob, footswitch and power socket all sharing that. I'd like the board to hold the knob and light and leave the rest on short wires, unless you see a neater way. Two layers, and I'll solder it myself, so nothing smaller than SOIC or 0805.
