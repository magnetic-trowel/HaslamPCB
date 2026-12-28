# Digital video tap for the Atari STE

A small buffer board that takes digital colour signals in an Atari 1040STE or Mega STE and sends them to a converter in the same case. Nobody should have to cut or desolder a 1989 motherboard. No processor.

**Signals**
- 13 inputs, 5 V logic: four bits each of red, green and blue, plus composite sync. Pixels last 62 ns at the shortest.
- Picked up at a row of colour resistors, 2.54 mm pitch. Owners solder 20 to 30 mm wires to the resistor legs; rigid pins crack joints.
- These lines also make the normal analogue picture, which must not visibly change.
- On the Mega STE the last four lines arrive in a different, unconfirmed order. I must be able to sort that out after fitting, with just a soldering iron: any of the four to any of their four outputs.

**Output**
- 200 mm of ribbon to my converter, which accepts 5 V logic. A keyed box header, 16-way or larger; size and pin order are yours, I will match them.
- Lines within 5 ns of each other, no ringing that reads as wrong colours.

**Power**
- 5 V from the computer's ageing supply on a soldered pair, under 60 mA.

**Fit**
- A strip 17 mm wide and 40 mm long beside the resistors, opening at one end onto 45 x 40 mm above some chips.
- 10 mm of headroom, mated plug included.
- Hand-solderable.
