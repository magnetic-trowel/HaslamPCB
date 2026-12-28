# Pocket tester and driver for expansion valve coils

When a refrigeration expansion valve sticks, my techs listen for clicks or spin a magnet on the body and guess. I'd like something pocket-sized that tests the coil, then drives the valve.

**What it connects to**

Unplugged stepper coils with five or six wires, through a short lead with six small clips. Five-wire coils have one common and four windings. Six-wire ones have two commons with two windings each. Most read 40 to 50 ohm from common to each wire, but I've seen 26 and I've seen 750. Colours mean nothing between brands, so the clips can go on in any order and the tool has to sort it out: find the common or commons, then show each winding's resistance within 2 % so a bad one stands out.

Equal windings all look the same to an ohmmeter, so working out which two are opposite halves of the same coil needs something cleverer. Which way is "open" can't be known from the wires, so give me a swap button.

**Driving**

Open or close by a counted number of half steps, 500 or so for full travel, at 30 to 90 a second. Coils are 12 V or 24 V. Resistance doesn't prove which, so the tech chooses and it always starts at 12. The worst case is 26 ohm at 12 V, about 11 W with two windings on, for up to 20 seconds. These windings are coupled in pairs: switch one and its partner swings the other way, well past the supply.

**Power**

One replaceable 18650 cell, charged by USB-C, good for a week of calls. It should still manage that 11 W on a half-flat cell in a 0 °C plant room.

**Abuse**

Somebody will clip it to a live control board, 24 V AC included. It should survive and warn them. Clips will short together.

**The rest**

Small display, four buttons that work with gloves on. About 65 x 110 mm overall with the cell, clip lead out of the top, USB at the bottom. Processor and switching scheme are your call. No radio or app, and four-wire valves can wait.

Thanks!
