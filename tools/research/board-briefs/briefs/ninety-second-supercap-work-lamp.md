# Work lamp that charges in 90 seconds

Battery work lamps are always flat and a winter in the van kills them. I want supercapacitors: drop it in the dock, find the bolts, pick it up full.

- **Storage:** two 350 F, 2.7 V D-size cells in series, on the board. They can differ by 20 % in capacitance, and neither may ever go over 2.7 V.
- **Charge:** dead to full in about 90 seconds. That's 10 to 12 A into what starts as a short circuit.
- **Light:** one white LED at 3 W, steady for at least 8 minutes while the cells fall to half voltage, then a dim warning.
- **Dock:** 24 V, 4 A mains supply on two spring contacts. It gets dropped in live, bounces, and sometimes goes in backwards.

It all lives in a sealed 50 mm bore tube, LED at one end and dock contacts at the other, so the board can't be wider than 40 mm or longer than 200 mm. Charger, LED and cells warm the same tube, and the cells must stay under 65 °C, docked repeatedly all day. It also has to charge and light at -20 °C.

One push button, and a charging light that says "full" and means it, for both cells. Out of the dock the contacts must be dead (it'll lie among spanners). Switched off, the electronics should take under 50 µA.
