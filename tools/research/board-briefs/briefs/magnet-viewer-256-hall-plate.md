# Live magnetic field plate for a motor rewind shop

About once a month a rotor in our shop goes back together with a cracked or weak magnet, and we find out on the test bench after a day's work. We rebuild permanent-magnet motors and magnetic couplings. Today the check is one man with a handheld probe, moving it pole by pole and writing numbers down. I want a plate he can lay a magnet, a coupling half or the side of a rotor on, and see the whole field on a laptop at once.

The sensing area is a grid of 16 by 16 linear Hall sensors at 5 mm pitch, so 75 mm between the outermost centres each way. The sensors measure the field perpendicular to the plate. I had the TI DRV5055 family in mind, but an equivalent in a similar package is fine. The picture should refresh 30 times a second so a rotor can be turned slowly by hand and watched.

What it has to tell us:

- Range of at least ±150 mT. Bare neodymium faces will go beyond that; clipped points must be recognisable as clipped, and we'll add a plastic spacer.
- After pressing a zero button, an empty plate should stay within 0.5 mT of zero for ten minutes, including the first ten after plugging in.
- The same magnet centred over any two sensors should read within 3 % once we have calibrated it. The calibration must stay in the unit, not on somebody's laptop.

It plugs into a laptop over USB-C, and some of ours are old, so it has to work on a plain 500 mA USB 2.0 port. That is the first catch. With every sensor on, the lot takes around 0.8 A typically and up to 1.3 A, and the plate gets warm. However you get round that, a sensor's reading must not depend on where it sits in the scan.

The second catch is the supply itself. These sensors put out half their supply voltage at zero field and scale with it, so a 1 % sag at the far end of the grid looks like a millitesla or more of magnet.

Mechanically, a 1 mm polycarbonate sheet rests directly on the sensors. The top face carries the 256 sensors, all the same height, and nothing taller. Everything else goes underneath, no more than 5 mm tall. One edge of the grid should come within 6 mm of the board edge, so the plate can be pushed up against a shaft shoulder; USB, the zero button and a status light go at the opposite end. It mounts by four screws outside the grid. Bear in mind that strong magnets will be set down on this thing all day. Steel or ferrite parts near the grid will bend the picture, and get pulled on.

The shop is 10 to 35 °C with grinding dust and static, so the USB port and button need protection. The processor, the scanning scheme and the converters are up to you. It only needs to send raw frames and calibrated frames; one of our lads will do the screen program. If a sensor dies it should be reported as dead, not painted as a weak pole.
