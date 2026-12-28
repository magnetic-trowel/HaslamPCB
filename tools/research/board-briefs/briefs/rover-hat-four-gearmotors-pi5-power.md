# Rover HAT+ for four gearmotors that also powers the Pi

The Raspberry Pi 5 on my four-wheel rover reboots whenever the rover reverses sharply. It's a final-year project, and I want one HAT+ and one battery.

- **Battery:** 3S lithium-ion, 9 to 12.6 V, sooner or later connected backwards.
- **Motors:** four 12 V brushed gearmotors, 0.5 A each when driving, 2 A stalled. It steers like a tank, so the two on each side always run together. No encoders.
- **Pi:** 5.1 V at 3 A through the header. A camera is the only thing plugged into it.

The test that matters is full speed forward to full reverse on both sides with a 9 V pack. The Pi's supply must stay above 4.9 V. A motor reversed at speed can pull twice its stall current, and it also pushes energy back. A slightly softer reversal is fine; a reboot isn't.

If the Pi crashes and commands stop, the wheels must stop within half a second.

On the bench I'll have the Pi's USB-C supply plugged in too, with the battery on or off. Nothing should mind.

Standard HAT size, 65 x 56.5 mm, with the ID EEPROM and room for the Active Cooler underneath. Motor and battery plugs must stay reachable. I solder connectors only; the rest is assembled. How the Pi talks to the board is up to you, as long as I can drive it from Python.
