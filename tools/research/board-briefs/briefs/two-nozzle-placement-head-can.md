# Head board for a two-nozzle pick-and-place machine

Most of what I fix on our shared workshop's home-built placement machine is broken wire. The controller sits on the frame, so nearly thirty conductors flex through the drag chain to the moving head. I want a board on the head itself, with only 24 V, ground and a CAN pair going down the chain.

**What is on the head**

| Item | Detail |
|---|---|
| 2 nozzle rotation motors | small bipolar steppers, 0.4 A per phase |
| 1 Z motor | bipolar stepper, 1 A per phase, lifts one nozzle as it lowers the other |
| 2 vacuum valves | 24 V solenoids, 2 W each |
| 2 vacuum readings | one per nozzle, through 4 mm tube |
| 1 Z sensor | slotted optical switch, blocked when both nozzles are level |

All three motors can turn together. I reckon on 1 A from the 24 V line at worst. The chain cable is about 2 m, and the board is at the end of the CAN bus.

**The job of the vacuum reading**

It tells us whether a part is on the nozzle. With our finest tip and an 0402 resistor, the reading sits around -60 kPa with the part on and only 3 kPa weaker without it. I need to tell those apart within 20 ms of asking, so 0.5 kPa of wobble is about all I can stand. A plain bridge sensor gives something like 1 mV per kPa. The catch is that the other nozzle's valve may be snapping off at that moment, and three motor drivers are chopping current a few centimetres away. Pressure sensors on the board or in the tube line are both fine by me, as long as each tube can be pulled off without bending anything.

**Motion**

Rotation decides whether a fine-pitch chip lands straight, so use good microstepping, and make motor current settable from firmware. Quiet drivers are a bonus, not a must. Moves arrive over CAN as a target and a speed, and the board runs them itself.

**When something goes wrong**

If the bus goes quiet for 250 ms, stop the motors but keep them energised and leave the valves alone, so the head doesn't swing and drop what it carries. After power-up nothing moves until told. The Z sensor must be readable at any time, because the frame controller won't travel until it knows both nozzles are up.

**Fitting it**

The finished board, connectors included, must stay under 60 g and inside 80 x 50 mm, since it bolts to a plate between the rotation motors. The head pulls about 2 g all day, so every connector needs a latch and heavy parts need to stay put. There is no fan, and the workshop reaches 35 °C. I replace things in place, so I want each plug labelled, and no two plugs that fit each other's socket if the mix-up would break something.

We write the firmware ourselves and like STM32, but any microcontroller with CAN and a free toolchain will do. Lights, cameras and the X and Y motors stay on their own wiring.
