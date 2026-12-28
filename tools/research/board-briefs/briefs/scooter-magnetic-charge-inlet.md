# Magnetic charging inlet for loan-fleet mobility scooters

The commonest call-out for our sixty loan scooters isn't a flat battery, it's someone with weak hands who cannot push the round charger plug in. I want a magnetic puck that jumps into place, and this is the board behind the scooter's half of it.

The scooter half has four bare contacts, 10 A each, on the outside of the seat post, their tails soldered to this board. Keys, wet sleeves and fingers will touch them, so unless a real puck is there they must be dead: under 1 mA into anything.

The puck is on the end of an ordinary 24 V lead-acid charger, 8 A at most, up to 29.4 V. I am making the puck to match your contact layout, and a passive part or link inside it is fine, but I won't open the chargers. Some of them put out voltage as soon as they are switched on. Others wait until they see a battery, so the board has to show them one, gently.

People will bring the puck in crooked, bouncing, or half a turn round, with the charger already on. No sparks, no damage. If it can charge either way round, excellent; if not, it should refuse and show a red light. They will also drive off with it attached. Breaking 8 A at the contacts every week is what pits them, so I'd like the current gone by the time they part.

Pitted contacts are the failure I expect. At 20 milliohms each, two of them make over 2.5 W in a plastic housing beside someone's leg. Measure the heat where it is made, and stop charging before the contacts pass 60 °C.

The scooter gives battery plus and minus, already fused at 15 A, and an inhibit wire that must be pulled to battery minus (20 mA) while a puck is attached, so the scooter won't drive. The battery sits between 18 and 29.4 V. Scooters are stored for a year at a time, so standing drain must stay below 30 µA.

A green light for charging, please. No firmware: my technicians have to be able to fault-find it with a multimeter. Coated and boxed; expect damp, road salt and 0 to 40 °C.
