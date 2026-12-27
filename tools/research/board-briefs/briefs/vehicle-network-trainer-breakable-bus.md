# A car network on a board that I can break on purpose

This board should act like a small car for evening classes at an automotive college: five nodes on one CAN FD bus, two of them also on LIN, and three also sharing a multidrop 10BASE-T1S Ethernet pair. Students get a scope and a scan tool, and have to find what I broke.

Faults come from switches under a lockable cover:

- CANH or CANL open between two nodes, or shorted to each other, to 12 V or to ground
- either CAN terminator removed
- a long stub added
- LIN open or shorted to ground
- one Ethernet terminator removed
- one node at the wrong CAN bit rate

With no fault selected, CAN must run cleanly at 500 kbit/s arbitration and 5 Mbit/s data. I'm told the switching hardware itself can spoil that. The opposite problem is that a board this size is too short to show real reflections, so I'll plug in coils of twisted pair: 5 m in the trunk and 10 m for the bad stub. Any combination of faults may be left on all day and nothing should burn or need replacing.

Each node needs a few LEDs, a button and a knob so it can play door, engine, dash and so on. My lesson code is for STM32G4, one per node, and I'd like to flash all five without moving a cable. Put scope hooks with a nearby ground at every node and either side of each break.

There's also a standard 16-pin OBD socket with 12 V on it for the scan tool, which might take 500 mA. Ours only speak classic CAN at 500 kbit/s, and plugging one in mustn't knock the FD traffic over. How is up to you.

Power is a 12 V, 3 A desk supply that someone will eventually plug in backwards. The board lies open on a bench, so up to 300 x 200 mm is fine, laid out so students can see the bus running from node to node. The fault switches must give nothing away: no telltale lights, and ideally no audible hint of which fault I picked.
