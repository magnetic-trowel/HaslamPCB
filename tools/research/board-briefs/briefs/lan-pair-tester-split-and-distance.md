# Pocket cable tester that catches split pairs and tells me where the break is

My present cable tester lights eight LEDs in order and calls everything a pass. Twice this year it passed a cable I had pulled with a split pair in it: every wire went to the right pin, but the wires in two pairs had been swapped at both ends, so the signals weren't on pairs that are twisted together. The link came up at 100 Mbit/s and dropped packets all day. And when it does find a broken wire, it can't tell me whether the break is in the plug I'm holding or above a ceiling 60 m away.

I want a handheld with one RJ45 socket, four buttons and a small graphic display that answers this from one end of the cable:

- For each pair: good, open, shorted, or split with which other pair.
- Distance to the open or short, 1 to 100 m. Within 1 m up to 30 m, and within 3 % beyond that. Velocity differs between cables and even between pairs, so I'm happy to calibrate on a known length first.
- How strongly each pair couples into the other three, as a simple comparison and not a certified figure.
- Full wire order, when a small passive plug is fitted at the far end. You decide what goes inside that plug; I'll build it separately.

A test of the whole cable should take under five seconds. Split pairs should be found on anything from 3 m up; below that, say it's too short to judge.

Echoes from a metre away are only about 10 ns behind the outgoing edge. From 100 m they arrive after about 1.1 µs, small and smeared. So the same front end has to recover almost at once from its own pulse and still see a weak return, equally well on every pair.

Now the nasty part. I never know what is on the other end. It may be a PoE switch putting up to 57 V between pairs, with enough current behind it to burn things, or a forgotten phone line with 90 V RMS ringing on top of its 48 V. A long unterminated cable can also hold a static charge. The tester must survive all of these in any wire order, warn me, and never connect the measuring circuit until it knows the cable is dead. A PoE switch that is only probing for a load puts out only a few volts, now and then. Nor should the tester look like something that wants power. Whatever protection you add sits right where the pulse goes in, and ordinary surge parts are capacitive enough to smear it.

Power is three AA cells, alkaline or lithium, so 2.7 to 5.4 V. I'd like ten hours of switched-on time from a set, which means about 150 mA average including the display. It should turn itself off, and it shouldn't drain more than 20 µA in the van.

The case is about the size of a TV remote, so keep the board within 65 x 130 mm, with the socket on the top short edge, display below it and buttons below that. It gets dropped, and works from -10 to 45 °C.

The processor, pulse generation, sampling method, wire switching and display are all your choice. I need a programming header but no USB, radio or logging.
