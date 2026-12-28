# Uncompressed 1080p60 HDMI capture for screen-comparison tests

A USB capture unit for automated test rigs. Our rigs drive products we make, capture their HDMI output and compare it with reference images byte by byte. Consumer capture sticks compress, sharpen or adjust colour, so every comparison fails. Units run unattended for weeks.

**Video**
- HDMI input up to 1920 x 1080 at 60 Hz from a cable up to 3 m long. No HDCP, audio or 4K.
- Output as raw 8-bit YUV 4:2:2 over USB 3, 5 Gbit/s, appearing as a standard USB camera on Linux and Windows without a custom driver.
- No compression, scaling or picture enhancement. The same input frame must always give the same output bytes; a fixed, documented conversion from RGB is acceptable.
- 1080p60 in this format is 1.99 Gbit/s of picture alone. Dropped or damaged frames must be detected and reported, never silently repeated.

**Monitor simulation**
- Scripts on the PC load a new EDID and pull hot-plug low or high for a chosen time, through the same USB cable.
- The last EDID survives a power cycle.
- The source may be powered while the unit is not, and the reverse. Neither may feed current into the other.

**Power and connectors**
- Powered only from the USB port: 5 V, 900 mA at most, down to 4.5 V at the connector. The shared hub makes it noisy.
- USB-C for the PC, either way up. Full-size HDMI opposite.

**Mechanical**
- Closed plastic case, no fan, room up to 40 °C. No larger than 80 x 50 mm, so it fits our rig slots.
- People plug cables in all day; both connectors need ESD protection that the signals can tolerate.

**What worries us**
- Three separate high-speed links meet in a very small space: HDMI at 1.485 Gbit/s per pair, whatever joins the chips, and SuperSpeed USB. An earlier prototype lost a few frames a day on the rig's USB hub and none on a bench supply.
- Full 1080p60 has to hold for weeks, not just in a short demonstration.

The chipset is open, but every part must be obtainable now, and firmware must be field-updatable over USB with a way back from a bad update.
