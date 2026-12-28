# Six-tube dekatron accumulator for a museum shop exhibit

**Purpose.** A desktop exhibit that adds and subtracts in six GC10B dekatrons, one per decimal digit. Where the glow sits in each tube *is* the number. Visitors press plus or minus under a digit and watch that tube move one place; when it passes zero, the next tube moves too, slowly enough that a carry ripples visibly along the row.

**The one rule.** The total may exist nowhere but in the tubes. Firmware may step and watch them, but a carry or borrow has to come from the tube itself showing that it reached or left zero.

**Tubes.** GC10B, salvaged, in octal sockets on this board, in one row at 42 mm centres to suit the panel. Only cathode 0 has its own pin; the other nine share one. From the 1964 maker's data: run them at about 310 µA, within 20 %, from 475 V through a ballast resistor. The glow moves when the two guide groups are pulled down about 80 V from a rest near +18 V, one after the other, at least 60 µs each, and the order sets the direction. Never put more than 140 V between guide and cathode.

**Controls.** Plus and minus for each digit, Clear and Demo: 14 panel switches on 300 mm leads. Clear brings every tube to zero, also at power-up, when the glow starts anywhere. Demo spins the tubes from a crawl up to a blur. It also starts by itself when the exhibit is left alone, because a glow parked for weeks damages the tube; losing the total is fine.

**Old tubes.** They stick and misfire. If a tube being cleared or spun goes a full turn without showing zero, light a fault lamp for that digit. Worse is the opposite: the guide pulses are large, the zero signal is a third of a milliamp, and a false zero is a false carry.

**Power.** 12 V, 1 A plug pack.

**Safety.** The public touches the keys, and shop staff change tubes. Opening the lid must remove the high voltage without relying on firmware. Within two seconds of that, or of pulling the plug, everything must be below 60 V. No single failed part may put high voltage on the key wiring.

**Mechanical.** Maximum 270 x 100 mm, flat under the panel, tubes upright. Sockets may be hand soldered.
