# Burn-in tray for forty SOT-23-5 regulators, half in the oven and half out

We build small downhole sensors, and two regulators failed early in the field, so I want to cook new ones forty at a time for 168 hours, sometimes 1000, and check them along the way without opening the door.

The parts are fixed 3.3 V LDOs in SOT-23-5 with the usual pinout (in, ground, enable, no-connect, out). Each gets 5 V in and a steady 50 mA load for the whole run, enable tied on. At that load each one sits something like 17 °C above the air, so I'll probably run the oven near 108 °C for a 125 °C junction, but please design the hot side for 125 °C air, run after run. I have a box of Wells 499-P44-00 clamshell sockets, through-hole, lid about 13 x 23 mm, and I need room for fingers to open each lid.

The shape comes from the oven. The hot area can be up to 260 mm wide and 240 mm deep. From there a neck no wider than 95 mm goes through a slot in the door, about 60 mm of insulation, and ends some 40 mm outside in a card edge. That edge plugs into a socket I already own: 44 contacts, two rows of 22 at 3.96 mm pitch, for a 1.6 mm board. Outside air is about 25 °C, and the edge must stay cool enough to touch.

Power comes from one bench supply, 5 to 6 V and good for 5 A, wired to the socket. The real draw is 2 A plus a bit. I'd like every regulator to see 5.0 V within 0.15 V.

What I read is forty output voltages, using a bench logger with 10 megohm inputs, at 0, 48, 168, 500 and 1000 hours. Half a percent absolute is fine. What I care about more is spotting a part that has moved by 0.2 % since last time, so the board's own drift has to stay below that. Forty outputs, power and grounds don't fit in 44 contacts with anything to spare. I can interrupt power to some parts for a few seconds to take a reading. How you share the wires is up to you; simple switches or active parts on the cool tail are allowed if they earn their place.

The whole point is that parts will die. A part may fail as a dead short from input to ground, input to output, or output to ground. When it does, I can live with losing it and up to four neighbours. I can't live with the other thirty-five going down at hour 700, or with one short making everybody else's reading wrong. I should be able to tell from the readings which socket it was, or at worst which group of five, so print the socket numbers large.

What worries me:
- Ordinary board laminate softens near our oven temperature, so use a grade with a Tg of 170 °C.
- Resistors and capacitors that look generous at room temperature have very little rating left at 125 °C, and the loads heat the parts I'm trying to hold at a known temperature.
- Resettable fuses trip on oven heat alone.

I'll want three of these, on two layers if the copper and the laminate allow it. I'll solder the sockets by hand.
