# Self-squaring for a router gantry with one Y output

**Problem.** CNC router, Y axis driven by two steppers, one per side. The controller has a single Y step/direction output and one Y limit input. After a power cut the gantry can sit 2 to 3 mm out of square. Today somebody shoves it against the stops by hand.

**Wanted.** A small board between the controller and the two external stepper drives. In normal running both drives get identical pulses. When homing, each side stops at its own switch while the other keeps moving, so the gantry pulls itself square. Controller firmware is Grbl and stays as it is.

**Behaviour**
- An operated switch blocks steps to its own drive only, and only towards the switch. Both sides must always be able to back off.
- The controller sees "home" only once both switches have operated.
- Bypass switch: both drives follow the controller regardless of the limits. Needed for fault finding.
- A lamp per side for "switch operated". A broken switch wire must show up there before anyone presses Home.

**Interfaces**
- From controller: step, direction, enable, 3.3 V or 5 V logic. Up to 100 kHz, step pulses as short as 5 µs.
- To drives: opto-isolated inputs, about 10 mA each at 5 V.
- Switches: mechanical, normally closed, on 4 m cables that share a drag chain with the motor leads.
- Power: 24 V from the machine supply.

**Watch for**
- A switch can operate in the middle of a step pulse. Each drive must see a full pulse or none. A clipped one may count on one drive and not the other, which is the error we are trying to remove.
- The board cannot tell homing from cutting. If motor noise looks like a switch for even a few steps during a job, one side drops behind and nobody knows until the part is scrap. Filter accordingly. The final approach is 100 mm/min and we want square to 0.05 mm, so there is time to be sure.

**Open.** Plain logic or a small programmable part, connectors, board size, DIN rail or screws. Pluggable terminals preferred. Emergency stop is handled elsewhere.
