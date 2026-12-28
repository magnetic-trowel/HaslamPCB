# Active bypass board for refurbished solar modules

At 15 A a Schottky bypass diode wastes about 6 W, and three of them share a sealed plastic box on the back of a solar module. The modules I refurbish are the ones where they cooked. I want a board with three MOSFET bypasses, one per cell section.

Modules have up to 24 cells per section, so 18 V each on a cold morning. Four cell ribbons solder along one long edge; two output cables leave the opposite edge. At most 90 x 55 mm, 10 mm tall, potted in clear silicone.

Each bypass carries 15 A continuously with the box at 85 °C and all three working, losing no more than 1.5 W apiece. There is no other supply: all sections may be shaded, and a good bypass leaves itself only tens of millivolts to live on. When shade clears, it must let go cleanly while hot.

Copper, ribbons and potting are the only heat path. The circuit floats at up to 1000 V from earth, so no metal may reach the outside.

Lightning nearby is the other killer. Each bypass should take repeated 500 A, 8/20 µs surges in either direction.

Failures go unnoticed, so give each section a light visible through the potting. With the array running in full sun, it should show me a shorted bypass; with cardboard over that section, an open one. A healthy bypass must pass both checks.

Twenty years outdoors, -40 °C upwards.
