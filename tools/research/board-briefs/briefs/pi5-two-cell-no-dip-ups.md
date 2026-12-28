# Two-cell backup supply for a classroom Raspberry Pi 5

Each group in my computing class runs a small server on a Raspberry Pi 5, and somebody always kicks a plug out. I'd like a backup board that sits on the Pi, takes a 12 V 3 A adapter on a barrel jack, and carries on from a two-cell lithium pack when the plug goes.

The pack is a ready-made 7.4 V, 2600 mAh one with its own protection circuit, good for 5 A. It has a three-wire lead, the third wire being a 10 k thermistor, and it lives beside the Pi. Charge it at about 1 A, and not when it is hot.

The board feeds the Pi through the 40-pin header at 5.1 V and up to 3 A. The servers have no hungry USB devices, so 3 A is plenty. Pulling the adapter or plugging it back in at full load must not bring up the Pi's under-voltage warning. Please keep the header above 4.9 V throughout.

**When the pack runs down.** The boards we tried let a tired pack recover for a moment, start the Pi, collapse and start again, all night. What I want instead:

- The Pi can see two simple signals on its GPIO pins: adapter missing, and pack nearly empty.
- A minute after the "nearly empty" signal, by which time the Pi has shut itself down, the 5 V goes off.
- It stays off until the adapter is back. A pack that recovers by itself must never restart the Pi.
- If the adapter returns during that minute, the 5 V still has to go off for a few seconds and come back, or the Pi sits there halted until somebody notices.

Over a six-week holiday, unplugged, the board should not drain the pack noticeably.

**Fit.** Use the HAT+ rules for mounting and the ID memory. The official Active Cooler sits underneath, so use spacers of at least 16 mm, and the camera, display and PCIe ribbons must stay reachable. Warm air from the cooler comes up at the board, so mind where the converter's own heat goes.

The Pi's own USB-C socket will be blanked off, so you needn't share the load with a second supply. A battery percentage is not needed either.
