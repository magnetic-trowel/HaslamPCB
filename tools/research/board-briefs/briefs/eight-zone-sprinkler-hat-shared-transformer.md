# Sprinkler HAT+ that runs the Pi from the valve transformer

Swapping an old irrigation timer for a Raspberry Pi 4 in the customer's garage currently takes a relay board, a USB supply and the valve transformer, all crammed in one box. I want a single HAT+ with one transformer feeding everything.

The transformer is a 24 VAC, 50 VA plug-in type, 50 or 60 Hz. Lightly loaded on a high mains day its peaks can pass 40 V. From that the board makes the Pi's supply through the GPIO header, 5.1 V at 3 A as the HAT+ rules ask. If somebody also plugs in the USB-C supply, nothing should be harmed.

There are eight zones, each an ordinary 24 VAC solenoid valve taking about 0.6 A as it pulls in and 0.2 to 0.3 A held. No more than two are open together, and my software starts them one at a time. Runs are up to 60 m of buried 18 AWG, with one common wire shared by all the valves.

What usually goes wrong:

- Splices get wet and short. A shorted zone must shut itself off and work again after the repair, with nothing to solder or replace. If the Pi goes down with it, it must come back with every valve closed.
- Valves that won't let go. The coil current lags the voltage, and I've had solid-state boards that switched on nicely and never switched off.
- Storms. The field wires pick up surges, and the Pi usually has a network cable in it. Think hard about how the Pi's ground relates to the valve common, which is effectively sitting in wet soil.
- Water left running. Valves stay shut during boot and when the Pi is halted, and close within a minute if the program hangs.

I'd like a light per zone that shows the terminal is really live.

It sits in a closed plastic box at up to 45 °C. Pluggable screw terminals please, all along one edge, and leave the SD card, USB and network sockets reachable. Include the ID EEPROM. The board can be bigger than a normal HAT if the terminals need it. How the valves are switched is your choice.
