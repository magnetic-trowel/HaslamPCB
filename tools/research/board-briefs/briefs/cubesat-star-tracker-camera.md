# Star tracker camera and processor for a 3U satellite

Commercial star trackers small enough for a 3U satellite reach about 8 arcseconds but cost more than the rest of our attitude system together. Ours is an Earth imager, built at a university, and we need to know where it points. We have the software side working on a desktop: it finds stars in a frame, matches the pattern against a catalogue with no prior guess, and gives an attitude. Now we need the camera and computer it flies on, as a single board behind a single lens.

**What it should achieve**

Four attitude solutions a second, 10 arcseconds one-sigma across the boresight and about 80 around it, while the satellite turns at up to 0.1 degree per second. Exposure is 100 ms. That means recording stars down to magnitude 5.5 with enough signal to find their centres to roughly a fifth of a pixel. In places the field holds only three or four stars that bright, so we can't afford to lose the faint ones.

**Optics and sensor**

The lens is a 16 mm f/2, in an aluminium barrel that we machine ourselves. We have been testing with the monochrome onsemi AR0144 (1280 x 800, 3 µm pixels, global shutter) and would like to stay with it. With that lens each pixel covers about 39 arcseconds and the view is roughly 14 by 9 degrees.

The barrel bolts straight to the board around the sensor. Its axis has to line up with the centre of the pixel array, which on many image sensors is not the centre of the package, so check the drawing. You may choose the bolt pattern, but give us a flat, stiff mounting area that is clear of parts. The barrel covers a 30 mm circle; where that sits on the board is up to you. If the board bends between bolts when it warms up, our boresight moves with it.

**Processing**

We want an FPGA from the Lattice ECP5 family because our star-finding logic is already written for it with open tools. A soft processor inside it runs the matching. It needs external memory for at least eight full 12-bit frames, a 2 MB star catalogue and working space. Bandwidth is modest: one 1.5 MB frame every 250 ms. Memory type is your decision, and we'd take boring and easy to route over fast.

Configuration flash must hold two images, one of which is never written in flight. If the current image fails to start, the board has to fall back to the other by itself.

**Connections to the satellite**

One locking connector on the side away from the lens carries:

- 5 V, 4.75 to 5.25 V, from a switched satellite supply that trips at 700 mA
- full-duplex RS-422 for commands, attitude and the occasional raw frame, up to 921.6 kbaud, 40 cm of cable
- a one-pulse-per-second input, also RS-422, so each exposure's midpoint can be time-stamped to 1 ms

Programming and debug can go on a separate connector that we leave empty for flight.

**Power, heat and vacuum**

We have 1.5 W on average for the whole board. Start-up current matters as well as the average, since a trip of the satellite's supply looks like a dead unit from the ground.

There is no air. Heat leaves only through the board's four corner mounting points and the lens barrel. The structure runs from -20 to +40 °C, and we would like the sensor no more than 10 °C above it. Dark current in the sensor climbs steeply with temperature, so an FPGA warming one side of it shows up as a slope across the background, right where the faint stars are. Yet the two talk over a fast link on an 80 mm board.

The other thing we're nervous about is the sensor's analog supply. On our breadboard, switching noise from the FPGA core converter drew faint horizontal bands in long exposures. They were only a few counts high, but that is enough to pull a faint star's centre off.

Radiation in our orbit is mild over a two-year mission and commercial parts are acceptable. We do expect latch-ups and upsets now and then. A part that latches must be noticed and power-cycled on the board before it cooks, and a hung processor must recover without a command from the ground.

**Mechanical**

The board is 80 x 80 mm to fit between our rails, with M3 holes near the corners. Parts on the rear can be up to 8 mm tall. Around the barrel we want nothing shiny or tall, and no LED anywhere that could light during an exposure. No electrolytic capacitors, and nothing that outgasses near the lens.

We'll assemble a few boards at a time and can place the image sensor ourselves. Component choices beyond the sensor and FPGA family are open, as are the split of supplies, the link between sensor and FPGA, and how many layers it takes, though we would rather not go past six. Baffle, lens, catalogue and gateware are ours.
