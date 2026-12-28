# NMEA 2000 output for an old Clipper Duet depth and speed display

The NASA Clipper Duet is a 1990s depth and speed display with no data output, and all six of our sailing school's boats have one. I want students to compare its reading with the chart on the plotter, so I need a board hidden inside the case that puts depth and speed on the NMEA 2000 network.

The instrument's processor writes the LCD contents to an HT1621 display controller over three 5 V logic lines (select, clock up to 300 kHz, data). Listen to those, rebuild the digits, send the standard messages once a second. When the display shows "OUT" (echo lost), send no depth, never an old one.

The instrument comes first. It must read as before with my board dead, unpowered or half-installed. The tap must barely load those lines and take at most 2 mA from the instrument's 5 V regulator. Main supply is the network: 9 to 16 V, 50 mA maximum, on a drop cable soldered to pads.

The case also holds a faint-echo sonar receiver. Converter noise there appears as false depths. The instrument has its own battery feed, so its ground and the network's must stay isolated.

There is room for 50 x 20 mm, 6 mm tall overall. The case is vented and gets damp. Tap wires are about 80 mm. No radio; include programming pads. The processor is your choice.
