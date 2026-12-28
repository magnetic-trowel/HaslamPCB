# Palm power and servo bus board for a sixteen-servo hand

Power wiring in the palm causes most of the lost hours on our picking trial with four robot hands. This board replaces it.

Each hand has sixteen XL330-M288 servos, four per finger. They want 5 V and draw 1.47 A each when stalled. The arm's wrist connector supplies 48 V on two arms and 24 V on the others, 150 W either way, so accept 20 to 60 V, including hot plugging and the bump when the arm brakes.

A hard grasp stalls everything: about 24 A at 5 V, held for up to 3 seconds. A normal shift averages 8 A. Going from idle to full stall, the rail must stay between 4.75 and 5.25 V at the board's connectors. The servos die above 6 V. Last spring one failed switching transistor put the arm voltage onto a whole hand, so no single failure in the converter may do that again.

The servo leads use 3-pin JST EH, good for 3 A per contact. A finger on one lead pulls nearly 6 A, hence our browned plugs. Give each finger two leads with two servos on each: eight connectors. A shorted lead should drop out alone, tell us which one it was, and come back on command.

Data is half-duplex serial at 3.3 V logic on the third pin, one independent bus per finger at 4 Mbit/s, all four busy together. One USB link goes to the arm computer; ordinary 12 Mbit/s USB won't carry that. Bus direction has to be released by hardware, or it clobbers the servo's reply. Today USB drops out during a hard grasp: servo current and data share a ground, and the computer is 3 m of cable away.

There is no airflow. The board must fit 80 x 60 mm, 14 mm tall with plugs fitted, one face against the aluminium back of the hand, which reaches 45 °C. At 90 % efficiency the full grasp is 13 W of heat, so have the board report its temperature and back off before it trips.

Technicians must swap it in ten minutes and read faults from LEDs. Converter arrangement, protection and USB interface are yours to choose.
