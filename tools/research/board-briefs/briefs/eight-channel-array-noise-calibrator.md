# Eight-channel noise calibrator for a coherent receiver array

This box sits between eight antennas and eight low-cost SDR tuners in a passive radar and direction-finding array. The tuners share a clock, but each starts with a random phase and sample offset. On command, the box disconnects every antenna and feeds all eight tuners the same broadband noise, so software can measure the offsets.

**Signal**
- 24 MHz to 1.7 GHz, 50 ohm.
- Receive mode: antenna to tuner loss no more than 2 dB, and at least 50 dB between channels.
- Calibrate mode: noise at each tuner port 25 to 35 dB above thermal, with no notches.
- Antennas suppressed by at least 50 dB while calibrating, and terminated rather than left open. A strong local broadcast station would otherwise correlate too.

**Matching, the reason for the board**
- Into 50 ohm loads, any two noise outputs agree within 2 degrees and 0.3 dB at 1.7 GHz. One degree there is only about 0.27 mm of track on ordinary FR-4.
- Differences may drift no more than 0.5 degrees between 5 and 40 °C.
- Real tuner inputs are a poor match, each in its own way. Unplugging one tuner should move the others by less than 1 degree.
- The antenna paths should match each other as well, to about 3 degrees.

**Quiet when off**
- In receive mode the noise source must raise any channel's noise floor by less than 0.1 dB.

**Control and power**
- One 3.3 V logic line, high for calibrate. Unplugged or undriven means receive.
- Settled within 20 µs, because each capture block begins with a noise burst.
- 5 V over a USB cable from the tuners' hub, 400 mA at most. That rail is noisy.

**Mechanical**
- Sixteen SMA connectors: eight antennas on one long edge, eight tuners on the opposite edge, all on 16 mm centres to suit the tuner rack.
- Metal box, board up to 150 x 90 mm.
- Antennas are outdoors, so the inputs must survive static without spoiling the loss.

How the noise is made, split and switched is open. Four layers on standard FR-4 preferred. No microcontroller, no internal calibration table, and no transmitting through it.
