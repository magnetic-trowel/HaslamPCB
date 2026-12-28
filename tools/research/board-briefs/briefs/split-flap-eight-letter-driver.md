# Driver for eight split-flap letters, chained along a wall

Each letter of our split-flap signs is a drum of flaps, a small geared stepper and a hall sensor that sees a magnet once per turn. I need a driver board for eight letters that chains, so that one controller can run a wall of 12 boards, 96 letters.

**Motors.** 28BYJ-48 style, the 12 V version, unipolar with five wires on the usual 5-pin 2.5 mm JST plug. Resistance varies between suppliers. The lowest I've measured is 120 ohms per winding, so 100 mA each, with two windings on at a time. All eight letters may turn together. The common wire goes to 12 V, and the board pulls the other four down.

**Sensors.** Eight open-drain hall sensors on three-wire leads up to 30 cm long, powered from the board at 3.3 V, about 5 mA each.

**Chain.** The controller is an ESP32 at 3.3 V. It sends coil patterns and reads the sensors back over one serial chain, refreshing every coil on the wall 1000 times a second. Boards are joined by 30 cm ribbon cables, and the controller may be a metre from the first. The controller must be able to tell from the data it reads back that the chain is intact and how many boards are on it. A half-seated ribbon should show up as a fault and not as a wrong letter. Every edge passes twelve boards, next to switching motor wires. One extra clock edge shifts every letter after it, so I care more about clean clocks than about speed.

**What went wrong before.** On our first version, the 12 V came up before the controller had booted, and the outputs woke up in a random state. With all 32 windings on, a board draws 3.2 A. A dozen of them pulled the supply down and it never started. Another time the controller crashed with coils energised. Each motor sat there turning 2.4 W into heat inside a plastic drum until it softened.

So all windings must stay off from the first volt of either supply, in any order, until the controller has sent real data. If valid refreshes stop for more than half a second, everything goes off by itself. The letters stay put without power, so off is always safe.

**Power.** 12 V arrives on screw terminals, with a second pair to pass it on. Four boards share one feed from a big supply, so the first board carries current for all four. If one board shorts, it should take out its own protection and leave its neighbours working. Bring 3.3 V along the chain or make it on each board, whichever you can defend.

**Fit.** The board sits behind the letters, which are 60 mm apart, and motor leads are only 24 cm. Keep it under 250 mm long and 60 mm deep, with motor and sensor plugs in letter order along one long edge and the chain connectors at opposite ends. Give each letter a sensor light, plus one for power and one for chain activity. We assemble these in batches, so cheap, common parts and two layers.
