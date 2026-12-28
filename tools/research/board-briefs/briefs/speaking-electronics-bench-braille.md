# A talking electronics bench for blind students

Breadboards are hopeless for the blind teenagers a friend of mine teaches electronics to: you can't feel whether a leg went in the right hole. I want one board that is the bench and the meter together, and says its readings out loud.

The front of the board is what the students touch. Twelve 4 mm binding posts that take bare wire, component legs or banana plugs, with finger room between them, each with a braille number and a push key next to it. Press one post's key, then another's, and the board says what is between them: "four point nine two volts". Three keys that feel different choose volts, ohms or continuity. Students power their circuits from battery packs of up to 12 V, clipped to two posts. Current gets its own separate pair of posts, a different shape, because a hidden ammeter shunt and fifteen-year-olds don't mix.

What it should measure:

| | Range | Good enough |
|---|---|---|
| Voltage, either polarity | 0 to 12 V | 1 % or 10 mV |
| Resistance | 10 ohm to 1 Mohm | 2 % |
| Current | 0 to 500 mA | 2 %, dropping under 0.25 V |

The 10 ohm end worries me, since whatever selects the posts may have more resistance than the resistor. The 1 Mohm end has the opposite problem: sweaty hands and twelve posts' worth of leakage. If there is already voltage across a "resistor" it should say so instead of giving a wrong number.

Students will connect the wrong thing. Any two posts, including the current pair, must survive 24 V in any mode and recover without anyone changing a fuse. Every post also gets static from fingers.

It needs a small loudspeaker that can be understood in a noisy classroom (1 to 2 W), a headphone jack that mutes it, a volume control you can feel, and a vibration motor for continuity and for warnings. Speech can be recorded clips, about 200 per language, two languages, loaded over USB as files. I'd like it talking within a second of the second key press. My last attempt's readings jumped with every syllable, since amplifier, motor and meter shared one cell.

Power is one lithium cell of about 2500 mAh, fixed inside, charged from USB-C at 5 V. A school week of ten hours' use between charges would be great. It should announce a low battery and switch off when forgotten. Plugged into a laptop, the board is suddenly connected to mains earth, and so is any circuit on the posts. I'd be happy if it refused to measure while plugged in.

Physically, the board is the top panel of a shallow tray and must fit an A4 drawer, so 290 x 200 mm at most. The front has only posts, keys, braille and the volume control, nothing sharp, hot or fragile. Everything else goes behind. Sockets sit on the far edge.

The braille has to be real braille: dots 2.5 mm apart, about 0.6 mm high, smooth, and lead-free since fingers live on it. I've been building dots by hand with an iron, because ordinary solder paste on a pad that size melts almost flat. Please find a repeatable way. I'm happy to hand-fit the posts.

No screen or Bluetooth. Which processor, how the posts get switched and how you do the speech are up to you.
