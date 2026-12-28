# Kitchen-drawer battery tester

Our next household gadget answers one question: is this battery any good? Lay it on the contacts and within a second a row of LEDs says good, weak or dead.

The circuit board is the front panel. Contacts, legend and lights face the user; everything else goes behind. There are three places to lay a battery: one for AA, AAA, C and D, one for 3 V coin cells such as the CR2032, and one for a 9 V block. No rechargeables.

Voltage alone flatters a tired battery, so we want a 100 ms load: about 500 mA for the round cells, 50 mA for the 9 V, 10 mA for coins. A fresh AA has only 0.15 to 0.3 ohm inside. A greasy contact can add as much, and must not turn a good cell into a weak one.

The tester has no battery of its own. It lives off whatever is being tested, down to a round cell that reads 0.9 V before the load goes on and collapses once it does. That cell must still get its "dead" light. Below that, no light is an acceptable answer.

People will put batteries in backwards, and will lay a 9 V down while a coin cell is still in place. Neither may harm the tester or the other battery.

Keep it cheap, and no bigger than the contacts need; a D cell is 61.5 mm long.
