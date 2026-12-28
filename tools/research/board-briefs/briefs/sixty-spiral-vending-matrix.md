# Driving sixty vending spirals over sixteen wires

You know the old snack machine I'm turning into a parts dispenser for the makerspace? The spirals are great, the electronics are dead. Could you design me a new board?

There are 60 spirals in 6 rows of 10. Each has a small 24 V DC gearmotor that takes 150 mA turning and 500 mA jammed. I'm not running 120 wires through the door hinge, so they're on a grid: 6 row wires, 10 column wires, one motor at each crossing. The harness is about 2 m long.

Each motor also has a home switch that closes once per turn, when the spiral is back in its rest position. I've already made a little tag for the back of each motor that puts everything on the same two wires. There's a diode in series with the motor, so it only runs with the row positive. The home switch sits across the same two wires with its own diode the other way round and a 1 k resistor. So you can only see the switch by turning the polarity round, while the motor isn't being driven. The tags are fixed; everything on the board is up to you.

What bothers me is current going where I didn't ask. With 60 motors and 60 switches on one grid there are plenty of roundabout routes, through two switches and somebody else's motor, say. I want exactly the chosen motor to turn, not a twitch from the others, and I want to trust that the home switch I read is the one I asked about. Those lines will have had a motor on them a millisecond before, with its kick when it switches off and the motor still coasting.

A turn takes about three seconds. Motor power has to be off within 50 ms of its switch closing or the spiral creeps out of position over the week; the gearbox stops it soon after. Wide items sit on two neighbouring spirals in the same row, so I need to run those two together. They won't reach home at the same moment, and each has to stop at its own.

Orders come from a Raspberry Pi over a 3.3 V serial port, half a metre away. The board should do the whole vend itself and answer with one of these:

- **Done**: it turned, came home, and something fell.
- **Empty**: it turned and came home, but nothing fell. There's a bought light-beam sensor across the drop chute for this, with a 24 V supply and an open-collector output that pulls low for as little as 4 ms.
- **Jammed**: too much current for too long, or never got home.
- **Missing**: no motor there.

If the Pi goes quiet halfway through a vend, finish the turn and stop. If the power dies halfway, nothing should move when it comes back until the Pi asks, but I'd like a list of spirals that aren't at home. A stuck program or a shorted harness wire mustn't leave a motor running or burn anything.

Power is a 24 V, 3 A supply already in the machine. The board screws to the inside of the back wall, where there's plenty of room, so make it easy to work on: pluggable connectors, with rows and columns clearly labelled. Any microcontroller you like, as long as I can reflash it without taking the board out.
