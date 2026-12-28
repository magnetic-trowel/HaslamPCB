# Contactless coil driver for Smiths and Jaeger dashboard clocks

Car clocks of the 1950s and 60s have a balance wheel kept swinging by a small solenoid, switched five times a second by tiny contacts that eventually burn away. The new board replaces the contacts and sits out of sight inside the movement.

It watches a dark stripe on a pale sticker under the balance wheel, using reflected infrared, and kicks the coil at the right moment in the swing. From a dead stop it must start the wheel unaided, with no pull cord, and it must recover by itself after cranking.

**Fit.** The outer edge follows a 44 mm diameter brass baseplate. The board covers roughly the half of that disc on one side of centre, and must clear a 14 mm circle in the middle where the gears turn. The live supply pillar comes up through a 5 mm hole 17 mm from centre, near one end, and a brass spacer clamps on the board there to feed it. The sensor belongs 12 mm from centre, midway round the half, looking up at the wheel about 4 mm above the board. Nothing else may stand taller than 2.5 mm. The underside lies flat on the bare baseplate, which is the car's earth and the board's only return, so insulate everything else there. The two fragile coil wires push into low-profile sockets.

**Electrical.** Nominal 12 V, 9 to 16 V running, always connected. One board must suit positive and negative earth cars. These cars have dynamos, tired wiring and unsuppressed ignition: expect surges of 40 to 60 V and faster spikes beyond 100 V of either sign.

The coil has thousands of turns of 0.07 mm wire. We estimate a few hundred ohms and it varies between clocks. It is irreplaceable, so no single fault, including crashed firmware, may leave it energised.

Cars sit for months, so average current should be under 2 mA including the kicks. An infrared emitter left on would spend that several times over. The coil's kick happens millimetres from the detector and must not be mistaken for the stripe.

Kick length and timing should be adjustable in firmware through small test pads. Dashboards reach 70 °C. Microcontroller, sensor and protection are your choice.
