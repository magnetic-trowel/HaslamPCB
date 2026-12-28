# Isolated HDMI link, 1080p60, source to monitor

Need: inline box between a workstation and an external monitor on a motor test rig. The monitor is bonded to the rig frame, the PC to building earth. Through the HDMI shield the two grounds meet, giving sparkles, dropped video and one dead graphics card. Break that connection.

Interfaces:
- HDMI type A in, from PC, 2 m cable.
- HDMI type A out, to monitor, 2 m cable.
- USB-C on the PC side, 5 V power only, 900 mA maximum. HDMI's own 5 V pin cannot run the board.

Must pass:
- 1920 x 1080 at 60 Hz, 8 bits per colour: 1.485 Gbit/s on each of three data lanes, plus the 148.5 MHz clock. Nothing faster.
- DDC at 100 kHz, both directions. EDID and HDCP come from the real monitor.
- Hot-plug detect, monitor to PC. With the board unpowered, the PC must see no monitor.

CEC, audio return and Ethernet are not needed.

Isolation: reinforced, 250 V RMS working, 5 kV RMS for one minute, 8 mm minimum creepage and clearance across the board. Shields and connector shells belong to their own side. Leakage across the barrier under 50 uA at 250 V, 50 Hz, any fitted capacitors included. Not a medical product.

Monitor side is powered through the barrier. It needs 5 V at 55 mA minimum on the HDMI output pin, protected against a shorted cable, plus whatever the electronics there draw.

Known difficulties:
- Available gigabit isolators speak LVDS. HDMI lanes are DC-coupled, pulled up to 3.3 V at the receiving end.
- Return current for the lanes stops at the gap. The isolated converter's switching noise appears across the same gap and will use both cables as an antenna. The last prototype failed Class A radiated emissions this way.
- A powered monitor feeds current back into an unpowered board through its pull-ups. No damage, no half-alive state.
- Connectors get plugged live. ESD parts must not spoil the lanes.

Mechanical: connectors at opposite ends, USB-C beside HDMI in. Closed plastic box, no fan, 0 to 40 °C. LED per side for power. Four layers preferred.

Isolator, translation, converter type and emissions measures: your choice.
