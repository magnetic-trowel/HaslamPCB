# Equaliser for the two batteries in a power wheelchair

When a power wheelchair comes back to our rehabilitation lab with dead batteries, usually only one of the two is ruined, because a small mismatch grew with every cycle. Each chair runs on two 12 V sealed lead batteries in series, 35 to 75 Ah. I want a board that stays in the chair and moves charge from the stronger battery to the weaker one, driving, charging or parked.

It connects to pair negative, the link between the batteries, and pair positive, on 0.5 m ring-terminal leads. The pair spans 21 to 30 V, with 40 V spikes when the motors brake.

What I need from it:

- Up to 5 A into the weaker battery, whichever it is. Full current from 100 mV of difference, tapering as they converge and finishing within 15 mV of each other.
- Less than 4 W lost on the board at full current. The battery box is closed and reaches 45 °C.
- Under 100 µA drawn when idle, equally from both batteries. Commercial units take up to 3 mA, which is half a 50 Ah battery in a year of storage.
- Stop if either battery falls below 10.5 V.

The measurement is the difficult part. What matters is the voltage at the battery posts, yet at full transfer the leads and fuses lose more than the difference I am trying to remove, while the motor controller draws tens of amps of chopped current. A board that believes its own terminals will stop early or hunt. The cure is yours to choose; extra thin wires are acceptable.

Leads may go on in any order, or reversed, without harm beyond a fuse. Many chairs also have a breaker in the link between the batteries. If it opens with the chair switched on, the board can see one half of its input reversed, and it must neither fail nor try to carry the chair's current. The batteries can deliver hundreds of amps, so no single failed part may set the leads glowing.

No firmware, please: a safety committee has to follow how it works. One light while charge moves is enough. Maximum 80 x 60 mm, 25 mm high, on top of a battery.
