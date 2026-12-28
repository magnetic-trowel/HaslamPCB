# Handheld tester for loose LVDS laptop and monitor panels

Pallets of bare panels reach our refurbishing shop with no history, and today a technician has to find a matching controller board before learning that the glass is cracked. We need a palm-size tester: clip on the right cable, see a picture within ten seconds, sort the panel, move on. About a hundred panels a day, handled by people who are not electronics engineers.

**What it must drive**

- Single-channel LVDS at 1366 x 768 and dual-channel up to 1920 x 1080, both at 60 Hz, 18 or 24 bit, with either of the two common bit mappings. At full HD that is roughly 520 Mbit/s on every data pair.
- Panel logic supply of 3.3, 5 or 12 V, up to 1 A continuous. Some panels gulp 2 A for a moment at switch-on, and that must not look like a fault.
- Two kinds of backlight: laptop panels with their own LED driver, which want 12 V plus enable and dimming signals, and monitor panels with bare LED strings, up to four at 20 to 60 V and up to 100 mA each. Total backlight power can be capped at 20 W.

Our adapter cables, up to 30 cm, all plug into the same connector on the tester. We make them ourselves, so you may define that connector and use spare pins to identify the cable. The panel's 3.3 V identification EEPROM should be read when there is one.

**Do not kill the panel**

This matters more than any picture feature. A typical 3.3 V laptop panel has an absolute maximum of 4 V on its supply, and it uses the same style of connector as panels that need 5 V. A wrong menu choice, a crashed processor or half-loaded logic must never be able to put a higher voltage on a panel than its cable allows. The LVDS lines also have to be quiet whenever panel power is off, and the backlight comes on last and goes off first. Cracked panels are often shorted, and cables get pulled live, including from a 60 V string output.

**Pictures**

Besides generated colour bars, greys and a one-pixel border, it must show a handful of stored photographs, loaded over USB. We have gateware for a single eight-bit 1.8 V HyperRAM at 200 MHz and want to keep that arrangement. It peaks at 400 MB/s. Full HD at 16 bits per pixel takes about 250 MB/s; at 24 bits it takes 373, which leaves almost nothing for overhead. We accept 16-bit photographs, but generated patterns must be true 24-bit. The memory interface needs to reach full speed on every unit, not just the good ones.

**Power and handling**

It runs from a USB-C PD supply of 45 W or more, and must say clearly when the supply is too weak for the chosen panel. A few buttons, a small display showing panel supply current, and a pass/fail lamp are enough. Panels and technicians both carry static, so every contact on the panel connector will be zapped. The case is hand-held and closed, with no fan.

FPGA, processor (if separate), converters and layer count are your decision. eDP panels, V-by-One televisions and old fluorescent backlights are out of scope.
