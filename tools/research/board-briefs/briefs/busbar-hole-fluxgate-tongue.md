# Plug-in DC current probe for a drilled busbar

We retrofit monitoring to battery and solar cabinets, where nobody will unbolt a busbar for a shunt. We can drill a 12 mm hole through it, though, so I want a probe that pushes in and reads the current from the field inside. TI's DRV425 fluxgates look right for it; a similar sensor is fine.

The bar is copper, 30 mm wide and 6 mm thick, at up to 400 V DC and 90 °C. Current is ±400 A. Once calibrated in place I'd like 1 % of reading plus 1 A of zero error at DC, from -20 to 85 °C, and to see ripple up to 1 kHz.

A moulded sleeve, closed at the tip, insulates and locates the probe. Its bore is 8 mm and 25 mm deep, with the middle of the bar's thickness 15 mm in. The rest goes in a head outside, about 25 x 30 mm.

The return bar runs alongside, 100 mm between centres, same current the other way. Its field, or any other, must not read as current or upset the sensors. Faults reach 2 kA; afterwards zero should come back within 2 A.

The monitor supplies 5 V ±5 %, 80 mA at most, and reads a differential signal, ±2 V at full scale around 2.5 V. The 1.5 m cable passes an inverter. It also needs telling when a reading can't be trusted. The plug must lock.
