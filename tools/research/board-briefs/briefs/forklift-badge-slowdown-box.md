# Forklift box that slows the truck near people on foot

A forklift's mast and load hide people. Everyone on foot at our site wears a UWB badge (Qorvo DW3000 family, channel 5, two-way ranging), and I need the box for the thirty trucks.

Four antennas go on the corners of the overhead guard, each on up to 5 m of low-loss coax. The box ranges up to ten badges from all four, five times a second and works out front, back, left or right. I want 15 m in clear view, 30 cm accuracy at the 6 m slow line. A badge leaking in through the wrong antenna's path puts the person on the wrong side.

Outputs:

- Contact into the truck's slow-speed input. Closed allows full speed; anyone inside the slow line opens it. Battery voltage, under 100 mA.
- 12 V warning lamp, 1 A, fed by the box.
- CAN to our logger.

The truck must drop to slow if the box loses power, the radio dies, the program hangs, a relay welds or an antenna cable gets crushed or pulled off.

One box for 24, 48 and 80 V trucks. Pump motors drag a 24 V truck to 16 V, and an 80 V one reaches 110 V on charge, plus spikes. The battery must stay isolated from the chassis, where the antennas bolt.

-25 to 50 °C, constant vibration. It's an aid, not a certified safety system.
