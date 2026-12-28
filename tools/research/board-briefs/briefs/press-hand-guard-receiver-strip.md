# Receiver bar for a home-built light curtain

This is the receiving half of a light curtain for small presses and cutters, which I'm making to learn how they work. It is a trial unit for the bench and for a machine with its proper guards still on. It is not a certified guard (print that on it), but design it as if a hand depended on it.

Each length is a strip with 16 infrared receivers, 20 mm apart, and I want to join up to four end to end with no gap in the spacing where they meet. That makes 64 beams. At that spacing it catches a hand, not a finger, which I've allowed for. The strips slide into aluminium channel, so 36 mm wide at most and exactly 320 mm long.

All lengths should be the same bare board. The first one also gets the brains, the power and output plug and the restart button; on the others those parts are left off.

The sending bar is a separate job with its own supply, up to 3 m away. It fires one beam at a time at 950 nm, and your board tells it when over a pair of wires in a 5 m cable. By the time a beam arrives it is worth a fraction of a microamp in the receiver. Daylight through the shop door is a hundred times that, and there are LED lights and a welder nearby. Each receiver must answer only to its own beam. Suggest the optics.

Supply is 24 V from the machine cabinet, 19 to 29 V. Two separate 24 V outputs each hold in a contactor, up to 0.5 A. Block any beam and both go off within 15 ms, with all four lengths fitted. They stay off until the beam is clear and I press restart.

No single thing going wrong may leave an output stuck on without the other one dropping and the unit refusing to restart. That covers a dead receiver, a crashed processor, a shorted output transistor, a crossed cable or a strip pulled off the end. The outputs have to be checked while they are on, and any interruption kept under 0.3 ms so the contactors never notice.
