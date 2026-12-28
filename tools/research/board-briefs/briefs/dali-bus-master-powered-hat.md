# DALI master HAT with built-in bus supply

**Need:** a Raspberry Pi 4 or 5 controls the lighting on one office floor over DALI. Up to 30 LED drivers sit on a single two-wire bus, about 150 m of cable. There is no bus supply on site, so the HAT provides it.

**Power in:** a 24 V DC supply with an unearthed output, in the same locked cabinet. It feeds nothing but this board, so its wiring can count as part of the bus. The Pi keeps its own USB-C supply. Do not feed the Pi from the HAT.

**Bus supply:** about 16 V at the terminals. The drivers take up to 2 mA each; I want 80 mA available at all times. DALI's hard ceiling is 250 mA, and the limiter must act within 10 µs.

**The awkward part:** every device talks by shorting the bus, so the supply spends about half of each message working into a near short, then has to bring the line back up cleanly. An installer will also leave the two wires twisted together over a weekend. That must do no harm at 45 °C inside a closed plastic cabinet, and the bus must recover by itself.

**Signalling:** transmit and receive at 1200 bit/s, Manchester coded, half-bit 417 µs. We are the only master. The bus counts as low below 6.5 V and high above 9.5 V. Don't make the transmit edges faster than they need to be. Linux on a loaded Pi will not hold this timing by itself. Solve that as you like.

**Isolation:** DALI runs in the same cable as 230 V mains and is only basic-insulated from it inside the drivers. Treat the bus as not safe to touch. The Pi, which people do handle, needs supplementary insulation for 230 V from the bus. A ready-made HAT we looked at joins the two grounds, which is why we are not buying it.

**Mechanical:** standard HAT outline and header, no ID EEPROM needed. Pluggable terminals for the bus and the 24 V, impossible to swap. One LED for bus healthy, one for traffic, and the Pi should be able to tell when the bus is shorted or dead.

**Not needed:** certification, a second bus, mains on the board.
