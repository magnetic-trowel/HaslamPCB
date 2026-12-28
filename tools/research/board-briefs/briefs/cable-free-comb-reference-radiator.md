# Battery comb source for the morning chamber check

We want a self-contained source to stand on our pre-compliance lab's turntable every morning. If its lines read the same as yesterday, the antenna, cables and receiver are fine. It is used only inside the shielded room.

**Signal**
- Lines every 10 MHz, usable from 30 MHz to 1 GHz, or every 50 MHz, usable up to 3 GHz. A switch selects.
- Field at 3 m, peak detector, best orientation: at least 30 dBµV/m at 30 MHz, 45 dBµV/m from 200 MHz up. Flatness is not required.
- Repeatability is the point: each line within 0.5 dB from day to day, over 18 to 28 °C and from full battery to cut-off. Absolute level can vary between units.
- Line frequency within 20 ppm.
- Nothing else visible between the lines, including from its own power supply.

**Radiating**
- No cables in use and no external antenna to screw on or bend. Built into the board, or a fixed element on it, is your choice.
- The battery and board are part of the antenna, so the battery must sit in one repeatable position, and swapping it for the same type must not move the readings.

**Power**
- Rechargeable lithium cell, eight hours of output per charge, charged from USB-C.
- Output disabled whenever USB is connected; a cable would change the pattern.
- When the battery is low it switches off cleanly. A sagging source that still looks alive is worse than a dead one.
- Automatic off after one hour.

**Mechanical**
- Plastic case, board no larger than 110 x 70 mm, 30 mm high inside. The case drops into a locating jig on the turntable.
- A bright "transmitting" light visible from the chamber door, and one push button.

Its lines will sit around or above the legal emission limits, so it must never start by itself, for example when a battery is fitted or charging ends.

How the edges are made is open: fast logic, a step-recovery diode, or something else that can be bought off the shelf. We only object to hand-selected parts and trimming that drifts. Leave us a way to measure the drive signal by cable on the bench, disconnected in normal use.
