# Full-size capacitive buckling-spring keyboard with a solenoid thumper

In the early-1980s keyboard we are reviving, every key is a buckling spring that rocks a small conductive plastic plate over copper on the circuit board. There are no contacts and no switches to buy. The mechanics are done; our student team needs the main board and has money for one order: five assembled boards for about 400 dollars. The end-of-term show leaves no time for a second spin.

**Keys.** 104, standard US layout, 19.05 mm pitch, one sensing site under each key centre. A site is two copper pads side by side, each about 6 × 8 mm with a 1.5 mm gap. The plate bridges them through the solder mask, so the pair behaves as two capacitors in series. We estimate 3 pF with the key down and under 0.3 pF with it up. The plate is conductive, so the pads must stay covered, and there can be no silkscreen, holes or bumps beneath it, since 25 µm of lift takes a serious bite out of the signal.

**What we need from the sensing.**
- Every key independent, with any number held at once.
- The whole array scanned 1000 times a second, and a USB report no later than 3 ms after a plate lands.
- Real readings, or at least an adjustable threshold, for each key. Plates vary, and we want to calibrate at power-up.

Lines run 400 mm across the board, and two neighbours over that length can couple by 10 pF, several keys' worth, before counting tens of pF to everything else. A big steel plate sits just behind the board. How you drive and sense it is up to you.

**The thumper.** A 24 V solenoid (60 ohm, 0.4 A) on a two-pin plug hits the case on each keystroke, about 8 ms per hit. That is roughly 77 mJ, and we want it to keep up with bursts of 15 keystrokes a second. USB is the only supply, so the energy has to be saved up between hits. The keyboard may skip a thump when short of energy; it may never skip or invent a key because of one. The coil fires within a few milliseconds of the next scan, on the same board and the same 5 V. Solenoids have burned out because a processor pin sat high during a firmware update, so the on-time needs a limit that doesn't rely on software. Without the thumper plugged in, everything else should work normally.

**Computer side.** USB-C, full speed, from a plain 5 V 500 mA port. Stay inside 500 mA with the thumper going flat out, and respect the USB limits for inrush and suspend. Our firmware is based on QMK on an RP2040, so keep that chip. We need a recessed button for the bootloader, a debug header and the three lock LEDs above the number pad.

**Shape.** The board is flat, 440 × 150 mm at most, because anything wider won't fit the assembly line. The underside lies on an insulating sheet against the steel plate, so all parts go on top, in a strip along the rear edge up to 25 mm deep, with 14 mm of height available. The USB socket faces the rear, left of centre. The case is metal, so expect static.

Two layers would help the budget a lot. If you conclude that the sensing needs four, say so and we'll find the money.
