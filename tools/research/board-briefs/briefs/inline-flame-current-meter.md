# In-line flame signal meter for a gas furnace

A dirty flame rod gives no warning until the furnace locks out. We want a meter that shows it coming, as a one-term college heating-lab project at 40 dollars per unit.

It is wired between the ignition control and the flame rod, on quarter-inch tabs. The control puts roughly 80 to 120 VAC on that wire. A flame passes a little more current one way than the other, leaving 0.5 to 10 µA DC, flowing from control to rod. We want that DC to within 0.1 µA, updated once a second.

Three lights: green above 2 µA, amber from 1 to 2, red below 1. A 0 to 5 V output, 5 V for 10 µA, feeds a logger, safely isolated from flame wire and furnace.

Power is the furnace's own 24 VAC, 20 to 30 V, one side tied to the chassis. The flame wire is not at chassis potential, so the measuring side has to float, and 10 pF to chassis already passes about 0.4 µA of AC.

The certified control still decides. With our board unpowered or its electronics dead, it must still act as a plain wire. No single failure may add DC that the control could mistake for flame, and a dead measuring side must show red.

The cabinet reaches 60 °C and is dusty. Furnaces that spark through the same rod are out of scope.
