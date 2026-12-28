# Coil saver that fits inside a solenoid valve plug

Some of the water and air valves I fit stay open all day, and the coils get too hot to touch. They need full current to pull in but only about a third to stay in. I want a little board that lives inside the valve's square DIN plug (form A, the 18 mm one) and does that by itself.

Two wires in, coil out. Nothing to program. When the existing switch closes, the coil gets everything for 100 ms, then drops to a third. Every fresh closing must give the full pull again, even after only 200 ms off.

One board for 12 V and 24 V DC coils up to 10 W, supply 10 % either way. It should work wired either way round. Don't waste more than 1 V during the pull.

When the switch opens the valve must let go within 50 ms. A board that keeps itself alive, or lets the coil current circulate, makes it hang. Some switches are PLC transistor outputs rated 0.5 A: they leak a little when off and trip on a big inrush.

It sits in a closed plastic plug on a warm coil, so allow for 70 °C around it. I have 24 x 24 mm and 12 mm of height. Short flying leads to the plug's screws are fine, and it shouldn't whistle.
