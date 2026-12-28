# 122 A switched resistor stage for testing PC power supplies

Our lab qualifies high-end computer power supplies. A 1.6 kW unit has to ride through 100 µs peaks of twice its rating on 12 V, which our electronic loads can't produce. The plan is brute force: several identical boards, each switching one 0.1 ohm chassis resistor across the supply. That is 122 A and 1.5 kW per board at 12.2 V. We'll start with three or four and may go to ten.

Each board must hold its resistor on for an hour, or chop it at 100 µs on and 200 µs off for the same hour. The supply under test ranges from 10.8 to 13.2 V and arrives on bolted lugs, as does the resistor.

Turn-off is the hard part. The feed cables are about 0.3 µH, which is 2 mJ at every turn-off, 3,300 times a second. The resistor itself may be anything from 1 to 5 µH, and at the top of that range it holds sixteen times more. None of it may be dumped in the switch or pushed back into the supply: a snubber on an earlier trial did exactly that, which invalidates the test. That board also oscillated at tens of megahertz while switching off.

A controller 2 m away sends a 5 V enable. The delay should be under 5 µs each way and match between boards within 1 µs. It gets back the current as an analogue signal, good to 2 % and 100 kHz, the resistor temperature from a type K thermocouple, and a fault line. The controller must stay isolated from the load current's return. The rack offers 24 V at up to 100 mA per board; when off, a board may take no more than 2 mA from the supply under test.

What costs us days is a silent failure. A shorted switch leaves 1.5 kW running, and no fuse will notice because the current is normal. The board must report "on when told off", and switch off by itself if the resistor overheats or the enable cable is unplugged. A fuse still has to catch a real short.

Boards sit in fan-driven air at up to 45 °C. Switches and cooling are your choice.
