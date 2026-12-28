# Earth-leakage watchdog for a floating 1000 V solar array

The solar array on our student workshop's metal roof has neither pole connected to earth, and the inverter has a transformer, so the first cracked cable or wet connector does nothing visible. It just leaves the roof waiting for a second fault, or for somebody's hand. The electrical supervisor won't let us energise it in October without an insulation monitor, and our budget is about 60 euros in parts per board.

The board connects to PV+, PV- and the roof's protective earth. The array sits between 200 and 1000 V in daylight and falls to nothing at night. Every five minutes the board should work out the resistance from each pole to earth. It must catch equal faults on both poles too, because simply comparing the two pole voltages misses those completely. We need 10 % accuracy from 30 kΩ to 500 kΩ, and a rough figure up to 5 MΩ so we can watch a connector getting worse.

Panels and cabling have capacitance to earth that varies with the weather. We're assuming 0.1 to 2 µF, so readings must wait until things have settled, with a passing cloud moving the array voltage meanwhile. The monitor itself must never pass more than 3 mA to earth.

Outputs are a changeover relay contact, 30 V at 1 A, which trips the inverter's enable input, and RS-485 to our data logger 40 m away. The trip level should be settable on the board from 30 to 300 kΩ. Loss of power must look like a fault. So must a broken earth wire, which would otherwise read as perfect insulation. At night it should report "cannot measure", never "healthy".

Supply is 24 V DC from the inverter cabinet, 19 to 29 V, under 3 W. The 24 V and RS-485 side is touched by students, so it needs reinforced insulation or equivalent from the array.

The board goes in a sealed box on an outside wall, -20 to 60 °C, with condensation some mornings. We'll coat it, but dirt or damp across the high-value resistors would make the board measure itself. Please make that hard to do.

Measuring method, processor and connectors are up to you.
