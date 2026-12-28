# Signal-wire viewer for ductless heat pumps

Indoor and outdoor units of a mini-split talk over one wire that uses mains neutral as its return. A meter just shows a jumping number, so a local installer asked us for a handheld. Parts have to stay under $60 a unit, and the demo is in ten weeks.

The tool connects by two fused leads, signal and neutral, and draws the pulses on a small screen: high and low levels, noise, missing replies, and which unit is probably talking. It doesn't decode anything.

Levels vary by maker. Pulses can be a few volts or over 100 V, and a silent line can sit near 300 V DC. Leads will get swapped, or land on 240 VAC, and it must survive and say so. We want ±450 V range, 0.5 V resolution and 20 kHz bandwidth, so pulse edges stay honest. The line is a weak current loop, so load it with no less than 10 megohms.

It's rated for fixed wiring, CAT III 300 V. Assume the neutral lead is live. Somebody will plug USB into a laptop while clipped on, so the user, buttons, screen and USB need reinforced insulation from the leads, always.

It runs eight hours on a rechargeable cell, charges and exports captures over USB-C, and fits a one-hand case. The rest is open. We'll be hand-probing prototypes, so mark clearly which area is dangerous.
