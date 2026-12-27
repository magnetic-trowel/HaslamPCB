# Infrared talk-and-listen ring for palm-sized swarm robots

The infrared ring boards on our research group's dozen old swarm robots are failing, and nobody makes them any more. Radio is no use here: the experiments need robots to hear only neighbours they can see, and to know roughly where each one is.

The ring goes round the robot's camera mast: 70 mm outside diameter, 36 mm hole, 8 mm of height above the board. It has to send in all directions at once and receive from all directions. For each packet I want its strength and a bearing good to about 45°.

We use short flashes, around 100 ns, so that a dozen robots can share the air with few collisions. Payload rate can be modest, 100 kbit/s between two robots. The range is from nearly touching (5 cm) to 50 cm, under ordinary LED and fluorescent room light with no direct sun, losing no more than one packet in a hundred.

I made a trial version with about half an amp through its emitters. At 50 cm the photodiode gave roughly 200 nA, and with a 20 MHz amplifier the comparator lost pulses in the noise past 40 cm. A larger photodiode catches more light but its capacitance eats the speed. At 5 cm the signal is a hundred times bigger and must still be read.

The second trouble is our own flash. Half an amp or more switching in nanoseconds sits a few centimetres from an input that cares about tens of nanoamps. The ring must hear a weak neighbour within 2 µs of its own last pulse.

The robot supplies its raw lithium cell, 3.3 to 4.2 V. Average draw should stay under 80 mA listening and 200 mA while talking, and the pulses mustn't dent the cell line, which also feeds the camera. Data goes to the robot over a 3.3 V UART at 1 Mbit/s on the same small connector, your choice. A cheap microcontroller should do coding and timing; no FPGA. A stuck output must not be able to leave the emitters lit.

How many emitters and receiving sectors, and how they share amplifiers, I leave to you. I'm building twenty, replacing every old ring at once.
