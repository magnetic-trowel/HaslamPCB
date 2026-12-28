# Deadbolt motor board that still opens on worn-out, frozen AA cells

This is the indoor half of a retrofit lock for cabins, garden offices and outbuildings that are unheated in winter. It turns an existing deadbolt with a small gear motor, takes commands over Bluetooth Low Energy or from a keypad outside, and runs on four AA cells. Owners of the locks we surveyed forgive a lot, but not a lock that dies while they are standing outside. Two things define success: about five years on a set of alkalines in ordinary use, and one more unlock when those cells are practically finished.

**Battery and lifetime**
- Four AA cells in series on a two-wire lead. Alkaline is normal, but people will fit lithium primaries, so the pack can read anywhere from 7.3 V fresh down to 3.6 V at rest. Cells do get fitted backwards; nothing should be harmed.
- Design use is 24 bolt movements a day. Count on 2200 mAh usable, which over five years is an average of 50 µA for everything.
- A healthy throw takes 0.5 s at about 200 mA, and at 24 a day that alone averages 28 µA. The board's standby draw, including Bluetooth advertising about once a second, position sensing and whatever leaks, should therefore be 15 µA or less from the pack. The remainder is margin for stiff doors.

**The last unlock**
- Worst case: each cell 0.9 V open circuit at -20 °C, with an internal resistance of 1 to 2 ohms. The pack is then a 3.6 V source behind as much as 8 ohms, which cannot deliver much over 0.4 W into any load, and a starting motor asks for several times that.
- In this state the board must still complete one full unlock, needing up to 2 J at the motor. It may take up to 60 s to get ready first, and it should signal that it is working on it.
- The radio, processor and position sensing must stay alive throughout. A reset halfway through a throw, with the bolt half out and the board unsure where it is, is the failure we most want to avoid.
- Warn early, while there are still weeks of use left. Resting voltage has misled us: it says little about cold or old cells.
- If the pack is too far gone for a complete throw, don't begin one.

**Motor and bolt**
- Brushed DC gear motor, nominal 6 V but usable from 3 V: 200 mA in a normal throw, 1.2 A at start or stall, both directions, on leads 60 mm long. Peak current must be limited, and the limit has to suit both a fresh pack and a dying one.
- Measure the bolt; don't infer it from running time. We need to tell "fully locked", "fully open" and "in between" apart, for which we can fit small magnets to the drive gear around the spindle.
- Someone can turn the inside knob by hand at any moment. The board must notice, even when asleep, and must never fight the hand.
- A reed switch on a short lead reports whether the door is shut.

**Radio and user interface**
- An nRF52-family part, since our firmware and phone app already run on it. Range is 5 m to a phone outside a steel-skinned door. The indoor cover is plastic, but the board's back is 5 mm from a metal mounting plate.
- One button, one two-colour LED and a small sounder.
- The keypad connects through the door by a six-way cable: switched 3 V at up to 20 mA, serial data both ways, and a wake line. Its far end is outdoors, where it can be shorted, soaked, or zapped by a dry glove. None of that may move the bolt, flatten the battery or stop the inside button working.

**Shape**
- Round, 60 mm diameter, with a 16 mm hole in the centre for the spindle. The motor and gears cover part of the front, so assume 8 mm of component height over half that face, 3 mm over the rest, and 2 mm on the back. Battery and motor connectors belong near the lower edge, away from the antenna.
- Three screws, placed as you like near the rim. -20 to +60 °C, with condensation likely.

**Yours to decide**
- How energy is stored for the last unlock, and whether it is kept ready or gathered on demand. Leakage, cold and size all have a say, and we have no favourite.
- The supply arrangement, motor drive, sensing method and antenna type.

We are not asking for mechanical design, the keypad, certification or app work. A field programming connector is enough for production.
