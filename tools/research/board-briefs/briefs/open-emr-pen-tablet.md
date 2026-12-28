# Drawing tablet for battery-free pens, with the sensing grid printed in the board

My drawing tablet still works electrically, but the maker dropped the driver two operating systems ago and the controller is a sealed blob. The pens are lovely and there are millions of them about. I want to build the tablet half again, openly, so that nobody can switch it off.

These pens have no battery. Inside is a coil and capacitor. The tablet drives a loop of copper near the pen for a short burst, the pen's circuit rings up, the tablet stops driving and listens to the pen ring down through the same loop. Comparing how strongly neighbouring loops hear it gives position. The two pens I own ring between 550 and 560 kHz; pressing the tip slides that by a few kilohertz, and the side button moves it by a different amount. Please cover 500 to 600 kHz so other people's pens have a chance.

**What it should do**

- Active area 200 x 140 mm, with the X and Y loops made from the board's own copper.
- 200 reports a second while drawing, each with position, pressure and side button. Finding a pen that has just arrived may take 50 ms.
- Pointer jitter under 0.1 mm with the tip on the surface, and position true to 0.5 mm after calibration, including the last centimetre before the edge.
- At least 250 usable steps of pressure, which means resolving the ringing frequency to roughly 20 Hz over one report.
- Hover tracking to 8 mm above the board. There will be a 2 mm plastic sheet on top, so the pen is never closer than that.
- Tilt can come later in firmware, provided the per-loop amplitudes are good enough to work it out.

It plugs into a computer with USB-C and is powered from that port: 5 V, 500 mA at most, over whatever 2 m cable is lying around. It should appear as a standard USB pen device with no driver. I also want a second mode that streams the measured amplitude and phase of each loop, because that is how I and others will improve the position maths. Full-speed USB is plenty for both. Choose any microcontroller with free tools and good documentation; firmware needs to be loadable over the same USB port, and a debug header would be appreciated.

**The mechanics**

The board is the drawing surface, so its top face has to be flat: no components, no through-hole tails poking up. Everything lives on the underside, in a strip outside the active area. I would like that strip along one long side only, with USB-C at one end of it, and the whole board no bigger than 240 x 175 mm. Parts may stand up to 5 mm. I will build a wooden tray around it and need mounting holes at the corners and along the strip, none inside the active area. Under the board there may be a desk with a steel frame, so I'm happy to stick a ferrite sheet on the back of the active area if you think it's needed. Tell me if so, and leave it a flat place to go.

**Why I haven't managed this myself**

I tried a quarter-size version. Three things beat me.

First, the loop that has just carried tens of milliamps of drive has to hear what may be only microvolts a few tens of microseconds later. My amplifier was still recovering while the pen, which fades in something like 50 µs, was already going quiet. I had tuned the loops with capacitors, so they rang on too, at a pen's own frequency.

Second, I put a ground fill beneath the grid out of habit, and the range collapsed. The pointer also bent towards the connections running from the far loops back to the electronics.

Third, my 5 V to 3.3 V converter switched at about 550 kHz, and I could draw a wobbly line with no pen in the room. Anything periodic in that band, or with a harmonic in it, is indistinguishable from a pen. Laptop chargers put noise on the USB supply too.

**Yours to decide**

Loop width, overlap and count, how the loops are selected, the drive waveform and strength, whether the signal is digitised directly or mixed down first, the supply scheme, and the layer count. This is one large board, and I'd like to order five without wincing, so use two layers if the grid and its connections really fit and four if they don't. Common parts with several sources are better than one clever chip, because the point is that anybody can build it.

No touch sensing, no display, no wireless and no battery.
