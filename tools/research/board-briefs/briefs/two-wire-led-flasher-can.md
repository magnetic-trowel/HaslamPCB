# Two-wire flasher that does not care what lamps it is driving

The round flasher can in my 1960s car is a hot-wire device: it only keeps time when two 21 W bulbs pull enough current through it. With LED lamps at the rear it no longer flashes at all. I would like an electronic one inside the same can, for my car and a dozen others in our club.

The awkward part is the wiring: the can has two terminals, battery feed and lamp load, and no ground anywhere near it. The circuit is therefore in series with the thing it switches. While the lamps are lit there should be almost no voltage across it, and while they are dark whatever current it takes for itself passes through the lamps. A single 1 W LED lamp must go fully dark, with no glow visible in an unlit garage.

What I want it to do:

- 60 to 120 flashes a minute, near 85, and roughly half on, half off. The rate should shift by less than 10 % between the lightest and heaviest load, and between 10.5 and 15 V.
- Load anywhere from one 1 W LED lamp to six 21 W bulbs (hazards with a trailer), so about 0.08 to 11 A. Cold filaments briefly draw around ten times their running current.
- No more than 0.25 V lost across it at 11 A.
- First flash within half a second of moving the stalk. Until then the can has had no complete circuit, so it wakes with nothing stored.

A chafed trailer wire will short the output sooner or later. The can should survive that, without mistaking cold bulbs for a fault. These cars have crude charging systems with no surge clamping, and some are positive earth. Swapping the two wires to suit is fine, but guessing wrong must not kill it.

The board has to slide into a 30 mm bore with 38 mm of usable depth, and carries two standard 6.3 mm blade tabs through the base. It hangs behind the dash in still air, -20 to 70 °C.

Some cars have a third terminal for a dashboard pilot lamp. Support it if it costs little, but the flasher must work with it unconnected.
