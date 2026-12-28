# Panel supply that goes above and below its input, 0-50 V at 5 A

Cheap 50 V, 5 A panel modules only step down, so a tool battery can't give our robotics team 24 V. We want a replacement that can.

**Input:** 12 to 55 V DC, hot-plugged from batteries and laptop bricks, sometimes backwards. Never pull more than 10 A: roughly 110 W out from 12 V, the full 250 W from about 27 V. Past that, back off gracefully. Make the 10 A adjustable, for small bricks.

**Output:** 0-50 V, 0-5 A, constant voltage or current, with remote sense and a real disconnect. We charge batteries, so the output can be live when the input isn't. Readback good to 0.1 % plus 5 mV and 5 mA. Ripple under 30 mV peak to peak, even where input and output are nearly equal.

If I set 20 mA and switch on into a bare LED, it should survive. Charge in output capacitors kills them today.

**Control:** STM32G4, our own firmware, a bought 1.44 inch SPI display, encoder, three buttons. USB for flashing and logging, without earthing the output through the PC.

**Fit:** the board slides through the old 71 x 39 mm panel cutout, 100 mm deep at most. Controls at the front, power terminals at the back. Small fan allowed; the room reaches 35 °C.

Converter, control loops and cooling are up to you.
