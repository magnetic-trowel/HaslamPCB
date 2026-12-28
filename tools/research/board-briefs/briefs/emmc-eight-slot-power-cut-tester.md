# Eight-socket eMMC tester that cuts the power mid-write

Replacement eMMC for car screens and machine controllers comes to me from brokers. Some chips are relabelled, some lie about capacity, and some work until the ignition drops during a write, after which the customer is back with a dead dashboard. My present tester does one chip at a time, and its "power off" is a relay that leaves the chip half alive through the data lines.

I want eight chips tested side by side, unattended, for days. They are 153-ball parts, 11.5 x 13 mm, in hand-operated sockets. Each slot needs the full 8-bit bus at 1.8 V, running up to HS200 (200 MHz clock). At that rate eight slots move 1.6 GB/s, so patterns have to be made and checked on the board. Only settings, results and logs go to my PC, over wired Ethernet.

Every slot has its own 3.3 V memory supply and 1.8 V interface supply. Allow 250 mA on each, plus the inrush when a chip starts. The board must cut a slot at a chosen moment in a write, placed to within 10 µs, in two ways:

- fast: both rails below 0.3 V within 200 µs
- slow: both rails ramping down over about 20 ms, the way a real module dies

Each fall should repeat within 10 %, whether the chip is idle or writing hard. Record both voltages and the current of each slot around the cut, finely enough to show me the fast one.

Off has to mean off. With the rest of the board live, a cut slot must stay under 0.3 V, with nothing creeping in through clock, command, data or reset. The other seven must carry on without a single bit error caused by their neighbour, and I want to change a chip in a dead slot while they run.

It sits on a bench and runs from a 12 V, 5 A brick. Give each slot a two-colour light beside its socket, and leave finger room to open the lids. Expect sockets to wear out: I'd like to replace one without scrapping the board.

One FPGA or several controllers, and how you shape the falls, is your decision. I don't need HS400.
