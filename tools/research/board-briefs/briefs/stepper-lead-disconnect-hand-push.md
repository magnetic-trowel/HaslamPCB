# Box that disconnects the stepper motors when the router is switched off

Our workshop has three small CNC routers, and people push the gantry out of the way by hand when the machine is off. The motors then act as generators and feed the dead controller. I have replaced five drivers this year.

I want a box that sits between the controller and its four motors. Motor power off: the coils are disconnected. Power back on: the coils are reconnected first, and only then may the drivers run.

The connections:

- four bipolar motors, NEMA 17 or 23, four wires each, up to 3 A peak per phase
- a tap from the motor supply, 24 to 36 V depending on the machine, which also powers the box
- the drivers' common enable line, 3.3 or 5 V logic, passing through the box so it can hold the drivers off; most are active low, one is not
- a "ready" output the controller can read, 3.3 or 5 V

The catch is that pulling a motor lead off a live driver kills it just as surely. So the box may never open a coil that is carrying current. When the supply goes it has to notice early, disable the drivers, let the current die away and only then disconnect, all while its own power is disappearing. The worst case is the emergency stop, which cuts the motor supply in mid-cut with all four axes energised. Sometimes the supply collapses in milliseconds, sometimes it sags for a second on the big capacitors. Both have to come out right, and so does somebody flicking the switch off and straight on again.

When the spindle starts, the supply dips by up to 3 V for a tenth of a second. That must not trip it, or we lose position and scrap the job.

If the box itself is dead or unplugged, the motors should be disconnected.

In normal use it carries full motor current for a whole shift, inside a control cabinet at up to 45 °C. The drivers chop that current at tens of kilohertz, right past your sequencing logic.

Pluggable screw terminals please, laid out so each motor's four wires stay together, with a light for "connected". Four mounting holes, nothing larger than 150 x 100 mm. I'd prefer no firmware.
