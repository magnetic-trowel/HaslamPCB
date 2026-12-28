# Mainboard for a spinning-drum watch with a coreless motor

Two spinning perforated drums on one shaft, hours and minutes, show the time in our student team's watch. LEDs inside flash as the holes go past and the digits hang in the air. Our first version used a drone motor and speed controller and flattened its battery in under an hour. For the second we have a 12 mm flat motor whose windings are printed on a circuit board. What we lack is electronics that fit the case. The show is in ten weeks, so there is time for one board order and maybe one fix.

**The motor.** Two phases, 90° apart, four wires. Each phase is about 3 Ω and under 5 µH, so to a normal PWM driver it is a resistor: put the cell across it and more than an amp flows almost at once. At speed (40 turns a second, eight-pole rotor) each phase wants only about 0.35 V peak and 50 mA rms, as a clean sine. Starting takes up to 0.4 A peak for a second. A linear driver would be lovely and quiet, but it would burn over ten times what the motor uses. We think the answer is switching with some filtering, but there is no room for a big inductor on all four motor wires. Convince us.

**The light.** Four amber LEDs on short wires, 100 mA peak each, flashes of about 20 µs, sometimes all four together. The drum surface moves at 1.5 m/s and we can see a dot that wanders by 0.05 mm, so each flash has to land within about 30 µs of the right drum angle, turn after turn. That needs both a steady motor and a good angle reading. The rotor's magnets pass 2 mm above one edge of the mainboard; sensing the field there, the winding voltage, or both, is up to you.

**Energy**

- One 150 mAh lithium polymer cell, 3.0 to 4.2 V.
- Five hours of lit display per charge. That is about 95 mW for everything: motor, LEDs, sensors and processor. Magnetic sensors left on could eat much of it.
- Three months on a shelf with the clock right to a couple of minutes, so aim for 20 µA or less asleep, including the motion sensor that wakes it on a double tap.
- Charging is 5 V through two gold-plated screw heads on the case back, which will meet sweat, keys, static and a cable put on backwards. They must not be live from the cell.

**The rest.** Our code is on low-power STM32 parts, so please stay in that family (L4 or U0, say). We need programming pads, one side button and nothing wireless.

**Size.** A 26 mm disc, parts on both sides, no more than 1.5 mm tall on the motor side and 2 mm on the cell side. The motor wires, LED wires and cell solder to pads at the rim.

What worries us is everything happening in one coin. The motor stage switches right beside sensors that are trying to see a smooth field, and the LED flashes yank the cell voltage by up to 0.4 A at exactly the moments when timing matters. If either gets into the angle reading, the digits wobble.

Money: five assembled boards for under 250 euros, so standard assembly and nothing exotic in the board itself. We will write all the firmware.
