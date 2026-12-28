# Pocket DNA copier with the heater built into the board

My sister teaches biology and wants a machine her class can hold, that copies DNA and shows it happening on a graph. My trade is refrigeration: I understand heat, not circuit boards, so I'll describe the job and leave the electronics to you.

Four ordinary 0.2 ml plastic tubes sit in a small aluminium block, about 40 x 20 mm at the base and 5 g, with fins at the sides. I machine the block. It screws down flat onto your board, and the copper in the board underneath it is the heater. No separate heater mat to come unstuck.

One run is 95 °C, then 60 °C, then 72 °C, thirty-five times over. I want the whole run done inside an hour. By my sums the block with full tubes needs heating at about 2 °C a second, and cooling at about 1 °C a second on average with a 5 V fan blowing across it. It must settle within half a degree of target, with no more than a degree of overshoot. The block sensor is yours to choose and place. It should read the block, not the board.

There's also a hot lid, 105 °C, that stops the water condensing in the tube caps. That's a film heater on a hinge with its own temperature sensor, connected by a short four-wire lead. Allow 5 W for it and tell me what resistance to order.

A blue light, around 470 nm, shines into each tube, and the dye in it glows green when there's DNA. Once per cycle, during the 72 °C step, the machine flashes the light and measures the glow of each tube through a coloured filter. She reckons the light sensor gives about a billionth of an amp at the end of a good run, and to see the curve start we need to notice changes a hundred times smaller than that. Tell me where to drill the block for the light; I'll make a black shroud too.

The lights and sensors have to be right beside the tubes, on a lump of metal going up and down 35 degrees every minute or so. Anything that drifts with warmth will look like DNA. The heater also takes amps, a couple of centimetres from that tiny signal, and I don't mind if it goes off for a second while you take the reading.

The same copper that brings power to the heater will carry heat away into the rest of the board. It will grow and shrink thirty-five times a run, a few hundred runs a year, and in my trade it's the joint at the edge of the hot bit that cracks. Cut the board to any shape you need.

Power comes from a USB-C phone or laptop charger, 30 W or bigger. If the charger only gives 5 V, it should say so on the screen and refuse to start. The same socket plugs into a laptop afterwards to copy the stored readings across. It wants a small colour screen on a plug-in lead, and three buttons.

It's for children: if the control goes daft with the heat stuck on, something that isn't the software has to cut both heaters. Block no hotter than 115 °C, ever.

The whole board should fit in 110 x 70 mm, with the tubes at one end and the USB at the other.
