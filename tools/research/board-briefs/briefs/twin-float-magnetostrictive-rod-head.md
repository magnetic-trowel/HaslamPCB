# Replacement head for a twin-float magnetostrictive tank rod

The maker of our plating shop's waste-oil tank gauges folded. The 3 m rods and floats are perfect; the cap electronics are dying.

A current pulse goes down a wire in the rod. Each magnetic float sends a twist back at roughly 2800 m/s to a coil at the top. One float rides the surface, the other the oil-water boundary, at least 60 mm apart.

On the bench the wire and its return measure 10 ohms and 4 µH, and want 2 A for 2 µs. The coil, about 200 ohms, gives a few cycles near 200 kHz: 5 mV peak from a float near the top, 1 mV near the bottom, plus an end echo.

I need both positions within 1 mm once calibrated, repeatable to 0.2 mm (70 ns), ten times a second, and the shrinking echo mustn't shift the reading. Floats come within 75 mm of the top, so the coil amplifier has 25 µs to get over the pulse fired beside it. Nearby rectifiers switch hundreds of amps.

Supply is 18 to 30 V from a panel 100 m away, in the same cable as RS-485 Modbus. Expect surges and swapped wires.

The cap tube is 32 mm bore, 120 mm usable: cable at one end, wire and coil at the other. Sealed, 0 to 60 °C, not an explosive area.

Everything else is up to you.
