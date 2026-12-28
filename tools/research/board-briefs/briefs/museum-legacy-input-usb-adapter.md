# USB adapter for museum mice, keyboards and joysticks

A frayed plug shorts, something resets, and the exhibit is dead until I get there. That is a normal day in our computer museum's hands-on gallery, where visitors use original 1980s and 90s input devices on modern PCs.

One box per table, one USB-C cable to the PC, every device appearing as standard HID. Sockets:

- PS/2 keyboard and PS/2 mouse
- Apple Desktop Bus, up to two chained devices
- 15-pin PC game port, both sticks: four axes, four buttons
- 9-pin round bus mouse (Microsoft InPort type)
- DE-9 for an RS-232 3D puck, wired like a PC's port; the puck is powered from the handshake lines

Staff swap these live. A 5 V pin shorted to ground, for hours, may kill only its own socket, and a light by that socket should say so. It recovers by itself, and nothing else may notice.

A full table can draw 850 mA, and some of our PCs offer only 500 mA. On those, refuse a socket visibly rather than brown out.

The joystick axes are just 100 kΩ variable resistors to 5 V. I want them steady to 1 % of full travel at 100 readings a second.

Firmware updates over the same cable. Sockets on the front edge, USB behind. Visitors shuffle across carpet, so expect static on every pin.
