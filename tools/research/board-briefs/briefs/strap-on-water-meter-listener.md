# Strap-on listener for my water meter

My water meter lives in a pit by the road that floods every winter. I want live usage and leak alerts at home, without cutting pipe or handing my data to some company's cloud.

The meter has a magnet turning inside. With a magnetometer taped to the brass I counted one magnetic cycle per 66 ml. Everything open is about 45 L/min, so 11 or 12 cycles a second. The toilet trickling at 100 ml a minute gives one every 40 seconds, and I want to catch that too.

The swing is only a few microtesla at the strap, on top of the earth's 50, with an iron lid and passing cars. The battery is steel and the radio gulps current, both right beside the sensing.

It should run five years on one lithium primary cell, sealed in potting. Constant listening will eat it.

Count on the board and send totals by licence-free 915 MHz radio, every 30 seconds while water runs, every few minutes otherwise. The house is 60 m away; a wet pit under iron may not allow that, so the receiver, which I'll buy separately, can move closer. If messages get lost, the count mustn't be.

Keep the whole puck under 110 x 70 x 45 mm, cell included, good for -10 to 40 °C. I'll need to change settings after potting.
