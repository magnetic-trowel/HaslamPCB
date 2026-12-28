# Four latching relays that let go when the power does

Four ordinary power relays held in all day burn about 1.6 W, close to 40 Wh, and the off-grid cabins I fit out have only a battery. Latching relays fix that, but they stay where they were when the supply dies, and then a water pump is still connected when somebody comes to work on it. I want a board with the first habit and not the second.

**What it does**

- Four inputs, one per relay. High means closed, low means open, from 3.3 V or 5 V logic. A disconnected input counts as low.
- Four separate contacts on screw terminals, each for up to 5 A at 12 or 24 V DC: lights, a small pump, a fridge.
- Supply is 5 V from a small converter that can give 500 mA in total.
- With nothing changing, the board takes less than 200 µA, whichever way the relays sit.

**When the 5 V goes**

- All four contacts open within half a second, whatever the inputs say.
- It has to work when the 5 V is unplugged, when it is shorted, and when a flat battery lets it sag from 5 V to nothing over several minutes. The slow one is what caught my last attempt. There, the half second runs from the voltage you decide is too low.
- A dip that recovers halfway through must not leave some relays open and others closed against their inputs.

**When it comes back**

- Start with everything open, and close nothing until the board has enough stored to open all four again. A few seconds' wait is fine.

The 5 A size of relay I have looked at wants 60 to 150 mA in a 5 V coil for at least 30 ms, and it won't move reliably much below 4 V. Several inputs may change together.

I'd like it without firmware, because I have to explain it to electricians. Relay type, storage, and whether the coils fire together or in turn are yours to pick. A small light per relay is welcome only if it fits the 200 µA. No mains on this board.
