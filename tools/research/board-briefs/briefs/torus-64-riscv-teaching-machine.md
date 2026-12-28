# A 64-processor machine students can see thinking

Second-year students of parallel computing write message-passing programs for a big shared cluster and never meet the network, the part I most want them to understand. I'd like a machine that sits on a desk: 64 tiny processors in an 8 by 8 grid, each able to talk only to its four neighbours. Rows and columns wrap around, so the right edge joins the left and the top joins the bottom. There must be no shared data bus between nodes. If a message has to cross the machine, somebody's program has to pass it along.

The nodes are CH32V003 microcontrollers in the 20-pin QFN package. They cost pennies, they run at 48 MHz, and our exercises already compile for them. With only 2 KB of RAM a student has to think. Count the pins before anything else: 18 usable I/O have to cover four links, the clock, programming and a light.

Each link must carry data both ways, with some form of handshake so a slow node can't lose data. The links will be driven in software, and I'd be pleased with 100 kB/s across one link while the others are idle. The wrap-around links are electrically much longer than the rest, but a student's program should never be able to tell which kind it is using.

Every node has an RGB light, placed so that the 8 by 8 pattern on the board matches the logical grid. When a wavefront crosses the machine I want the back row of a seminar room to see it. Around 10 mA per light at full brightness is plenty.

One more microcontroller, your choice, is the host. It connects to a laptop by USB-C and has to:

- load the same program into all 64 nodes at once, in about ten seconds
- load, halt, reset and read back any single node without disturbing the others
- start the whole machine together
- carry on working when a node is dead, and say which one

Starting together matters more than it sounds. I have seen a many-core hobby build where each chip ran on its own internal oscillator, and the blinking lights drifted apart within minutes. Here all nodes need a common clock. After a start command they should be executing the first line of the student's program within a microsecond of each other, and still be in step at the end of a two-hour class. When I released four dev boards from reset together, their lights were already out of step. A clock input that sees one ragged edge will quietly put that node a tick behind forever.

Power comes from the same USB-C socket. I estimate a bit over 1 A at 3.3 V with everything running and all the lights white, and it can go from almost nothing to all of that in one instant whenever the class presses start. That mustn't reset anybody. On a laptop port that offers only 500 mA the machine should still work with the lights turned down, and it must know which kind of port it has.

The board will be handled bare, on rubber feet, by about thirty people a week, so keep all components on the top. No larger than 220 x 220 mm, so it fits our storage trays. Printed row and column numbers, please, and a reachable test point on each node's clock. Four layers is fine.
