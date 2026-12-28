# 1U CubeSat side panel with a torquer coil in the copper

Replacement for our wire-wound torquer panels. On the last satellite a coil driver fault kept resetting the attitude computer. Now the coil goes inside the board.

One panel, 98 x 82 mm, an M2.5 screw in each corner:

- **Outside:** two triple-junction solar cells, 80 x 40 mm, bonded by us. About 2.4 V and 0.5 A each, in series, with protection against a shaded cell. The string goes straight to the connector; the charger is elsewhere. A coarse sun sensor sits beside them.
- **Inside:** all other parts, 3 mm high at most, plus one small locking connector.
- **Coil:** at 25 °C, at least 0.02 A·m² in either direction from the 5 V bus, using under 0.3 W, strength adjustable.

The connector carries 5 V, the solar string, and I2C at 3.3 V shared with five identical panels. The flight computer reads sun level, panel temperature and coil current through it.

If the bus hangs, the computer reboots or our 5 V dips, the coil must switch off. A broken panel must not pull the shared bus or the 5 V rail down.

The panel swings from -40 to +80 °C every orbit, in vacuum. The torquer should be the only magnet on it: 0.5 A of solar current circling the edge would spoil magnetometer readings.

No magnetic parts. Layer count is up to you.
