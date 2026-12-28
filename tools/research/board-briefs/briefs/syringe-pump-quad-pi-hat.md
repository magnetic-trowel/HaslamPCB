# Raspberry Pi HAT for four syringe pumps

My chemistry students dose reagents with printed syringe pumps, and I'd like one Raspberry Pi 4 to run four of them. Each pump has a small bipolar stepper (NEMA 11 or 17, 200 steps, 0.6 A per phase) turning a 2 mm pitch screw.

The four run at unrelated speeds, often all at once. One might creep at 10 microlitres an hour from a 10 mL syringe, about six full steps an hour, while its neighbour refills in 30 seconds. The creeping one mustn't deliver in jerks. Our Python script gives targets and speeds, but Linux is hopeless at timing steps, so the board must make them.

Every pump has empty and full switches to ground, on half a metre of cable beside the motor leads. Hitting one must stop that pump in that direction even if the Pi is busy. If the script goes silent for ten seconds, all four should stop.

One 24 V, 2.5 A supply feeds everything, including the Pi: 5 V at 3 A through the header. Sooner or later a student will also plug in the Pi's USB-C supply, or leave only that one connected. Neither may hurt anything.

Please use the standard HAT outline and holes, with the HAT+ identification memory. Motors and switches should unplug separately, with connectors that can't be swapped. The Pi's own sockets stay reachable.
